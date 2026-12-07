"""Minimal one-shot and interactive command-line interface."""

import argparse
import sys

from openai import APIError, APIStatusError, RateLimitError

from skill_agent.graph import MODEL_ID, route_prompt, run_prompt


def _error_message(error: APIError | RuntimeError | ValueError) -> str:
    if isinstance(error, RateLimitError):
        retry_after = error.response.headers.get("retry-after", "")
        hint = f"Wait {retry_after}s before retrying." if retry_after.isdecimal() else "Try again later."
        return f"OpenRouter returned HTTP 429 for {MODEL_ID}. {hint}"
    if isinstance(error, APIStatusError):
        return f"OpenRouter returned HTTP {error.status_code}."
    if isinstance(error, APIError):
        return "Could not complete the request to OpenRouter."
    return str(error)


def main() -> None:
    parser = argparse.ArgumentParser(description="Four-skill LangGraph agent")
    parser.add_argument("--route-only", action="store_true", help="Print the validated route as JSON")
    parser.add_argument("prompt", nargs="*", help="Prompt to send (omit for interactive mode)")
    args = parser.parse_args()
    if args.route_only and not args.prompt:
        parser.error("--route-only requires a prompt")
    if args.prompt:
        prompt = " ".join(args.prompt)
        try:
            if args.route_only:
                print(route_prompt(prompt).model_dump_json(indent=2))
            else:
                print(run_prompt(prompt))
        except (APIError, RuntimeError, ValueError) as exc:
            print(f"Error: {_error_message(exc)}", file=sys.stderr)
            raise SystemExit(1) from None
        return

    print("Four-skill agent. Type /exit to quit.")
    while True:
        try:
            prompt = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        command = prompt.strip().lower()
        if command in {"/exit", "/quit"}:
            return
        if not command:
            continue
        try:
            print(f"Agent: {run_prompt(prompt)}")
        except (APIError, RuntimeError, ValueError) as exc:
            print(f"Error: {_error_message(exc)}", file=sys.stderr)


if __name__ == "__main__":
    main()
