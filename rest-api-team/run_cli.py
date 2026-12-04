"""Запуск системи з термінала зі збереженням звіту і трасування.

uv run python run_cli.py "опис вимоги" [--mode team|solo|coordinator]
"""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from pathlib import Path

from google.adk import Workflow
from google.adk.runners import InMemoryRunner
from google.adk.workflow.utils._workflow_hitl_utils import create_request_input_response
from google.genai import types

APP_NAME = "rest_api_team"


def node_of(event) -> str:
    node = (event.node_info.path or "") if event.node_info else ""
    return node.split("/")[-1]


def text_of(event) -> str:
    if event.content and event.content.parts:
        return "".join(p.text or "" for p in event.content.parts)
    return ""


async def drain(runner, session, message, trace, calls, tokens, started) -> list:
    """Читає події запуску; повертає відкриті запити до людини."""
    pending = []
    async for event in runner.run_async(
        user_id="student", session_id=session.id, new_message=message
    ):
        text = text_of(event)
        route = event.actions.route if event.actions else None
        from_model = (
            text
            and event.author != "user"
            and not (
                isinstance(runner.agent, Workflow) and event.author == runner.agent.name
            )
        )
        if event.usage_metadata or from_model:
            calls[event.author] += 1
        if event.usage_metadata:
            tokens[event.author] += event.usage_metadata.total_token_count or 0
        trace.append(
            {
                "t": round(time.perf_counter() - started, 2),
                "author": event.author,
                "node": node_of(event),
                "route": route,
                "text": text[:2000],
            }
        )
        for call in event.get_function_calls() or []:
            if call.name == "adk_request_input":
                args = call.args or {}
                pending.append(
                    {
                        "id": call.id,
                        "message": args.get("hint") or args.get("message", ""),
                    }
                )
    return pending


def ask_human(message: str) -> bool:
    print(f"\n{message}")
    try:
        return input("Підтвердити публікацію? [y/N] ").strip().lower() in {"y", "так"}
    except EOFError:
        return False


async def run_once(agent, request: str, confirm=None) -> dict:
    """Виконує агента або граф один раз і повертає стан, трасування і метрики."""
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id="student"
    )
    trace, calls, tokens = [], defaultdict(int), defaultdict(int)
    started = time.perf_counter()
    message = types.Content(role="user", parts=[types.Part(text=request)])
    for _ in range(3):  # не більше трьох питань людині за запуск
        pending = await drain(runner, session, message, trace, calls, tokens, started)
        if not pending:
            break
        asked = pending[-1]
        approved = confirm(asked["message"]) if confirm else False
        trace.append(
            {
                "t": round(time.perf_counter() - started, 2),
                "author": "human",
                "node": "human",
                "route": "approved" if approved else "rejected",
                "text": asked["message"],
            }
        )
        part = create_request_input_response(
            asked["id"], {"confirmed": approved, "hint": "", "payload": None}
        )
        message = types.Content(role="user", parts=[part])
        session = await runner.session_service.get_session(
            app_name=APP_NAME, user_id="student", session_id=session.id
        )
    session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id="student", session_id=session.id
    )
    return {
        "state": dict(session.state),
        "trace": trace,
        "llm_calls": dict(calls),
        "tokens": dict(tokens),
        "seconds": round(time.perf_counter() - started, 2),
    }


def main() -> None:
    from google.adk.models import Gemini

    from app.agent import MODEL, build_workflow
    from app.baseline import build_solo_agent
    from app.coordinator import build_coordinator
    from app.nodes import render_report

    parser = argparse.ArgumentParser()
    parser.add_argument("request")
    parser.add_argument(
        "--mode", choices=["team", "solo", "coordinator"], default="team"
    )
    parser.add_argument("--yes", action="store_true", help="підтверджувати без питання")
    args = parser.parse_args()

    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    builders = {
        "team": build_workflow,
        "solo": build_solo_agent,
        "coordinator": build_coordinator,
    }
    agent = builders[args.mode](model)
    confirm = (lambda _: True) if args.yes else ask_human
    result = asyncio.run(run_once(agent, args.request, confirm))

    if args.mode == "coordinator":
        for step in result["trace"]:
            print(f"{step['t']:>6}s {step['author']:<20} {step['text'][:90]!r}")
        print(f"\nLLM calls: {result['llm_calls']}, time: {result['seconds']} s")
        return

    state = result["state"]
    if args.mode == "solo" and "solo" in state:
        state = {
            **state["solo"],
            "request": args.request,
            "revisions": 1,
            "stop_reason": "single call",
        }
    report = state.get("report") or render_report(state)
    print(report)
    print(
        f"\n[{args.mode}] LLM calls: {result['llm_calls']}, "
        f"tokens: {sum(result['tokens'].values())}, time: {result['seconds']} s"
    )

    out = Path("runs") / time.strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.mode}_report.md").write_text(report, encoding="utf-8")
    (out / f"{args.mode}_trace.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
