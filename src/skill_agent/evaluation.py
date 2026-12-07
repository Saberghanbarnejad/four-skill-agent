"""Small, transparent routing evaluation set and exact-match scoring."""

import argparse
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from skill_agent.graph import MODEL_ID, route_prompt
from skill_agent.schemas import RouteDecision, Skill


@dataclass(frozen=True)
class EvaluationCase:
    prompt: str
    expected_skills: tuple[Skill, ...]
    second_skill_uses_first_result: bool = False


CASES = (
    EvaluationCase(
        "Summarize this in one sentence: The city opened a new library. It offers free classes on weekends.",
        (Skill.SUMMARIZER,),
    ),
    EvaluationCase(
        "این متن را خلاصه کن: امروز باران شدیدی بارید و چند خیابان بسته شدند. "
        "شهرداری از مردم خواست از مسیرهای جایگزین استفاده کنند.",
        (Skill.SUMMARIZER,),
    ),
    EvaluationCase("Translate into Persian: The train leaves at seven.", (Skill.TRANSLATOR,)),
    EvaluationCase("این جمله را به انگلیسی ترجمه کن: من فردا به دانشگاه می‌روم.", (Skill.TRANSLATOR,)),
    EvaluationCase("What is 18 * (7 - 2)?", (Skill.CALCULATOR,)),
    EvaluationCase("حاصل ۱۲۵ تقسیم بر ۵ چیست؟", (Skill.CALCULATOR,)),
    EvaluationCase("Set a 10-minute timer for me.", (Skill.GENERAL_CHAT,)),
    EvaluationCase("سلام! برای یک استراحت کوتاه بین جلسه‌ها چه پیشنهادی داری؟", (Skill.GENERAL_CHAT,)),
    EvaluationCase('Translate this sentence: "The meeting starts at noon."', ()),
    EvaluationCase(
        "این خبر را خلاصه کن، متن اصلی را به انگلیسی ترجمه کن و حاصل ۷ × ۶ را هم حساب کن: "
        "موزه روز جمعه تعطیل است.",
        (),
    ),
    EvaluationCase(
        "First summarize this note in one sentence. Then translate the original note into Persian: "
        "The museum opens at 10. Admission is free on Fridays.",
        (Skill.SUMMARIZER, Skill.TRANSLATOR),
    ),
    EvaluationCase(
        "اول این خبر را در یک جمله به فارسی خلاصه کن. بعد همان خلاصه را به انگلیسی ترجمه کن: "
        "شهرداری سه‌شنبه پارک جدیدی افتتاح کرد. این پارک مسیر دوچرخه و زمین بازی کودکان دارد.",
        (Skill.SUMMARIZER, Skill.TRANSLATOR),
        second_skill_uses_first_result=True,
    ),
)


def is_correct(decision: RouteDecision, case: EvaluationCase) -> bool:
    return (
        tuple(decision.selected_skills) == case.expected_skills
        and decision.needs_clarification == (not case.expected_skills)
        and decision.second_skill_uses_first_result == case.second_skill_uses_first_result
    )


def describe_route(skills: Sequence[Skill], clarify: bool, handoff: bool) -> str:
    order = " -> ".join(skill.value for skill in skills) or "no skills"
    return f"{order} (clarification={str(clarify).lower()}, handoff={str(handoff).lower()})"


def report_evaluation(list_only: bool, transcript: TextIO | None) -> None:
    def emit(line: str) -> None:
        print(line, flush=True)
        if transcript is not None:
            print(line, file=transcript, flush=True)

    emit(f"Model: {MODEL_ID}")
    correct = 0
    errors = 0
    for index, case in enumerate(CASES, start=1):
        expected = describe_route(
            case.expected_skills, not case.expected_skills, case.second_skill_uses_first_result
        )
        emit(f"\n{index:02}. {case.prompt}")
        emit(f"    Expected: {expected}")
        if list_only:
            continue
        try:
            decision = route_prompt(case.prompt)
        except Exception as exc:  # Keep the report complete if one model call fails.
            errors += 1
            emit(f"    ERROR {type(exc).__name__}: {exc}")
            continue
        passed = is_correct(decision, case)
        actual = describe_route(
            decision.selected_skills, decision.needs_clarification, decision.second_skill_uses_first_result
        )
        emit(f"    {'PASS' if passed else 'FAIL'}: {actual}")
        if decision.clarification_question:
            emit(f"    Question: {decision.clarification_question}")
        correct += int(passed)

    if list_only:
        emit(f"\n{len(CASES)} expected routes. No API calls made.")
    else:
        emit(f"\nExact route accuracy: {correct}/{len(CASES)} ({correct / len(CASES):.1%})")
        emit(f"Route mismatches: {len(CASES) - correct - errors}. Request or validation errors: {errors}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check the router against 12 fixed expectations")
    parser.add_argument("--list", action="store_true", help="Print prompts and expectations without API calls")
    parser.add_argument("--output", type=Path, help="Save a UTF-8 transcript to a new file")
    args = parser.parse_args()

    try:
        output = args.output.open("x", encoding="utf-8") if args.output else nullcontext()
    except OSError as exc:
        parser.error(str(exc))
    with output as transcript:
        report_evaluation(args.list, transcript)


if __name__ == "__main__":
    main()
