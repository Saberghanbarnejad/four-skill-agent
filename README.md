# Four Skill Agent

A small Python CLI for an AI Engineer take-home. It uses LangGraph to route a request to Summarizer, Translator, Calculator, or General Chat. A request can run up to two skills.

## Run it

You need Python 3.11+ and an OpenRouter API key. Copy `.env.example` to `.env` and set `OPENROUTER_API_KEY` before running the CLI. Keep `.env` local. [Get an OpenRouter API key](https://openrouter.ai/keys)

**Windows PowerShell**

```powershell
python -m venv .venv-win
.\.venv-win\Scripts\python.exe -m pip install -e .
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

**macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
[ -f .env ] || cp .env.example .env
open -e .env
```

After saving `.env`, try this on Windows:

```powershell
.\.venv-win\Scripts\python.exe -X utf8 -m skill_agent.cli 'حاصل (۱۲۵ ÷ ۵) + ۲٫۵ چقدر است؟'
```

On macOS, use `.venv/bin/python` in place of the Windows executable. The example returns `27.5`. Run the CLI without the prompt for interactive mode. Add `--route-only` before a prompt to inspect the route as JSON.

## How it works

```mermaid
flowchart LR
    Start([Input]) --> Router[Router and Pydantic validation]
    Router -->|Missing information| Clarify[Clarification]
    Router --> First[First skill]
    First -->|Another step| Second[Second skill]
    First -->|Done| Combine[Combine]
    Second --> Combine
    Clarify --> End([Reply])
    Combine --> End
```

The router returns an ordered plan. Pydantic enforces the four allowed skill names, the two-skill cap, and the rules for clarification. The graph keeps the original prompt in state for the current request.

I run skills in sequence so a request like “summarize this and translate that summary” can pass the actual summary to Translator. If the request asks to translate the original, the second step uses the original source. Each step gets its own instructions. This also keeps dispatch simple for independent steps, at the cost of running them one at a time. The CLI shows both results for a completed pair.

The router asks a question when it is missing a detail such as the target language, or when the user needs to pick two of three requested skills. General Chat handles conversation and requests outside the specialist skills. Each request starts with fresh state.

| Skill | Prompt and execution |
|---|---|
| Summarizer | Follows the requested focus, length, and language while preserving the source facts. |
| Translator | Uses the requested target language and keeps the names, numbers, and meaning of its source. |
| Calculator | Extracts an expression. Python normalizes Persian and Arabic-Indic digits, then evaluates only allowed arithmetic through the AST. The evaluator caps expression length, exponent size, and intermediate values. |
| General Chat | Replies in the user's language and explains its limits for actions such as starting a timer. |

In an early Persian chain, Summarizer also translated the result and changed “Monday” to “today.” I narrowed its prompt to one output and added rules for time references. That helped, but the prompt-only retry still mixed the two tasks. Separate step instructions and a later model change helped the full chain pass. [Prompt versions and observed outputs](docs/prompt-iteration.md)

## Model

The app uses OpenRouter with `nvidia/nemotron-3.5-lightning:free`. It has **30B total parameters**, under the 35B limit. The router and calculation extractor use tool-call arguments for structured responses. [OpenRouter free endpoint](https://openrouter.ai/nvidia/nemotron-3.5-lightning:free) · [NVIDIA model card](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16)

## Evaluation

I ran 12 fixed prompts in English and Persian on December 7, 2026. The router matched **12/12 (100%)** with zero request or validation errors. A match requires the right skill order, clarification decision, and output handoff. The set covers all four skills, a missing target language, a three-skill request, and dependent and independent pairs. [All 12 prompts, expectations, and actual routes](docs/evaluation-results.txt)

Using the Python executable from setup, run `python -X utf8 -m skill_agent.evaluation --list` to see the cases without API calls. Run `python -X utf8 -m skill_agent.evaluation --output docs/evaluation-rerun.txt` for a live run. Use a fresh file name to keep previous results.

I also checked three full CLI responses: a Persian summary followed by an English translation, the Persian-digit calculation above, and a Persian General Chat reply. The first General Chat attempt hit the free-tier rate limit. On retry, the CLI replied in Persian, explained that it could not start the timer, and gave steps for setting it on Android and iPhone.

## Limitations

The routing score covers this small set. Source fidelity and translation quality need separate checks. For a production version, I would add a larger bilingual test set, monitoring for tool and provider failures, and a plan for rate limits. Calculator handles basic arithmetic with Python numeric types, so floating-point results can be approximate.

## AI use

I used ChatGPT to draft the initial scaffold and Codex to help implement, debug, and review the project. I ran the live CLI checks and routing evaluation.
