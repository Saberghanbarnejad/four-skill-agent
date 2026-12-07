"""LangGraph definition: one structured router, four skill nodes, one combiner."""

import os
from typing import TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from skill_agent.calculator import CalculationError, format_number, safe_calculate
from skill_agent.prompts import (
    CALCULATION_EXTRACTION_SYSTEM,
    GENERAL_CHAT_SYSTEM,
    ROUTER_SYSTEM,
    SUMMARIZER_SYSTEM,
    TRANSLATOR_SYSTEM,
    TWO_SKILL_STEP_SYSTEM,
)
from skill_agent.schemas import CalculationPlan, RouteDecision, Skill, SkillResult


MODEL_ID = "nvidia/nemotron-3.5-lightning:free"


class AgentState(TypedDict, total=False):
    user_prompt: str
    route: RouteDecision
    results: list[SkillResult]
    final_response: str


def create_model(*, max_retries: int = 0) -> ChatOpenAI:
    load_dotenv()
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is missing. Copy .env.example to .env and add your key."
        )
    return ChatOpenAI(
        model=MODEL_ID,
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=0,
        max_retries=max_retries,
        timeout=45,
    )


def _response_text(message: object) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = (part.get("text") if isinstance(part, dict) else part for part in content)
        return "\n".join(part for part in parts if isinstance(part, str)).strip()
    return ""


def _make_skill_node(skill: Skill, model: ChatOpenAI):
    system_prompts = {
        Skill.CALCULATOR: CALCULATION_EXTRACTION_SYSTEM,
        Skill.SUMMARIZER: SUMMARIZER_SYSTEM,
        Skill.TRANSLATOR: TRANSLATOR_SYSTEM,
        Skill.GENERAL_CHAT: GENERAL_CHAT_SYSTEM,
    }

    def execute(state: AgentState) -> dict:
        decision = state["route"]
        results = state["results"]
        prompt = state["user_prompt"]
        system = system_prompts[skill]
        if decision.step_requests:
            request = decision.step_requests[len(results)]
            prompt = request.instructions
            source = request.source_text
            if results and decision.second_skill_uses_first_result:
                source = results[0].text
            if source is not None:
                prompt = f"Step instructions:\n{prompt}\n\nSource:\n{source}"
            system = f"{system}\n\n{TWO_SKILL_STEP_SYSTEM}"
        messages = [SystemMessage(content=system), HumanMessage(content=prompt)]
        blocked = False
        if skill == Skill.CALCULATOR:
            extractor = model.with_structured_output(CalculationPlan, method="function_calling")
            plan = extractor.invoke(messages)
            if not isinstance(plan, CalculationPlan):
                plan = CalculationPlan.model_validate(plan)
            if plan.clarification:
                text = plan.clarification
                blocked = True
            else:
                try:
                    result = safe_calculate(plan.expression or "")
                    text = f"{plan.expression} = {format_number(result)}"
                except CalculationError as exc:
                    text = f"I couldn't safely evaluate that expression: {exc}. Please restate it using basic arithmetic."
                    blocked = True
        else:
            text = _response_text(model.invoke(messages))
            if not text:
                raise RuntimeError(f"{skill.value} returned an empty response")
        return {"results": [*results, SkillResult(skill=skill, text=text, blocked=blocked)]}

    return execute


def build_graph(model: ChatOpenAI | None = None):
    """Build and compile the graph; injection keeps routing easy to inspect."""

    llm = model or create_model(max_retries=1)

    def route(state: AgentState) -> dict:
        decision = route_prompt(state["user_prompt"], model=llm)
        return {"route": decision, "results": []}

    def clarification(state: AgentState) -> dict:
        return {"final_response": state["route"].clarification_question}

    def choose_next(state: AgentState) -> str:
        decision = state["route"]
        results = state["results"]
        if decision.needs_clarification:
            return "clarification"
        if results and results[-1].blocked and decision.second_skill_uses_first_result:
            return "combine"
        if len(results) < len(decision.selected_skills):
            return decision.selected_skills[len(results)].value
        return "combine"

    def combine(state: AgentState) -> dict:
        results = state["results"]
        if len(results) == 1:
            final = results[0].text
        else:
            is_persian = any("\u0600" <= char <= "\u06ff" for char in state["user_prompt"])
            names = {
                Skill.SUMMARIZER: "خلاصه" if is_persian else "Summary",
                Skill.TRANSLATOR: "ترجمه" if is_persian else "Translation",
                Skill.CALCULATOR: "محاسبه" if is_persian else "Calculation",
                Skill.GENERAL_CHAT: "گفت‌وگوی عمومی" if is_persian else "General Chat",
            }
            final = "\n\n".join(f"{names[item.skill]}\n{item.text}" for item in results)
        return {"final_response": final}

    graph = StateGraph(AgentState)
    destinations = [skill.value for skill in Skill] + ["clarification", "combine"]
    graph.add_node("router", route)
    graph.add_node("clarification", clarification)
    graph.add_node("combine", combine)
    for skill in Skill:
        graph.add_node(skill.value, _make_skill_node(skill, llm))

    graph.add_edge(START, "router")
    graph.add_conditional_edges("router", choose_next, destinations)
    graph.add_edge("clarification", END)
    for skill in Skill:
        graph.add_conditional_edges(skill.value, choose_next, destinations)
    graph.add_edge("combine", END)
    return graph.compile()


def route_prompt(prompt: str, model: ChatOpenAI | None = None) -> RouteDecision:
    """Run only the router, as required for a repeatable routing evaluation."""
    if not prompt.strip():
        raise ValueError("Prompt cannot be empty")
    llm = model or create_model()
    router = llm.with_structured_output(RouteDecision, method="function_calling")
    decision = router.invoke(
        [SystemMessage(content=ROUTER_SYSTEM), HumanMessage(content=prompt)]
    )
    return decision if isinstance(decision, RouteDecision) else RouteDecision.model_validate(decision)


def run_prompt(prompt: str, model: ChatOpenAI | None = None) -> str:
    if not prompt.strip():
        raise ValueError("Prompt cannot be empty")
    result = build_graph(model).invoke({"user_prompt": prompt})
    return result["final_response"]
