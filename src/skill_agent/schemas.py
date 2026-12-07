"""Validated data contracts used at the router and calculator boundaries."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator


def _normalize_absent_tool_text(value: object) -> object:
    if isinstance(value, str) and value.strip().casefold() in {"", "none", "null"}:
        return None
    return value


OptionalToolText = Annotated[str | None, BeforeValidator(_normalize_absent_tool_text)]


class Skill(StrEnum):
    SUMMARIZER = "summarizer"
    TRANSLATOR = "translator"
    CALCULATOR = "calculator"
    GENERAL_CHAT = "general_chat"


class StepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instructions: str
    source_text: str | None = None


class RouteDecision(BaseModel):
    """The router's complete, bounded decision for one user request."""

    model_config = ConfigDict(extra="forbid")

    selected_skills: list[Skill] = Field(max_length=2)
    step_requests: list[StepRequest] = Field(default_factory=list, max_length=2)
    second_skill_uses_first_result: bool = Field(strict=True)
    needs_clarification: bool = Field(strict=True)
    clarification_question: OptionalToolText = None
    rationale: str = Field(description="Short internal explanation for the route")

    @model_validator(mode="after")
    def validate_route(self) -> "RouteDecision":
        if len(set(self.selected_skills)) != len(self.selected_skills):
            raise ValueError("A skill may only be selected once")
        if Skill.GENERAL_CHAT in self.selected_skills and len(self.selected_skills) > 1:
            raise ValueError("General chat cannot be combined with a specialist skill")
        skill_count = len(self.selected_skills)
        if skill_count == 1 and len(self.step_requests) == 1:
            # A single skill always receives the original user input.
            self.step_requests = []
        if skill_count == 2 and (
            len(self.step_requests) != 2
            or any(not request.instructions.strip() for request in self.step_requests)
        ):
            raise ValueError("A two-skill route requires one non-empty request per skill")
        if skill_count < 2 and self.step_requests:
            raise ValueError("Unexpected step requests for a route with fewer than two skills")
        if self.second_skill_uses_first_result and skill_count != 2:
            raise ValueError("A result handoff requires exactly two skills")
        if self.needs_clarification:
            if self.selected_skills:
                raise ValueError("A clarification route cannot select execution skills")
            if not self.clarification_question or not self.clarification_question.strip():
                raise ValueError("A clarification route requires a question")
        else:
            if not self.selected_skills:
                raise ValueError("A non-clarification route must select at least one skill")
            if self.clarification_question is not None:
                raise ValueError("A non-clarification route cannot include a question")
        return self


class CalculationPlan(BaseModel):
    """Expression extraction result; arithmetic is evaluated in application code."""

    model_config = ConfigDict(extra="forbid")

    expression: OptionalToolText = None
    clarification: OptionalToolText = None

    @model_validator(mode="after")
    def require_expression_or_question(self) -> "CalculationPlan":
        if bool(self.expression) == bool(self.clarification):
            raise ValueError("Provide exactly one of expression or clarification")
        return self


class SkillResult(BaseModel):
    skill: Skill
    text: str
    blocked: bool = False
