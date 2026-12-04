"""Збирає звіти обох систем на запитах експерименту для сліпої оцінки.

uv run python -m eval.collect_reports -> eval/reports_raw/*.md
"""

import asyncio
import json
from pathlib import Path

from run_cli import run_once

HERE = Path(__file__).parent
OUT = HERE / "reports_raw"


async def run_with_retry(agent, request: str, attempts: int = 5) -> dict:
    for attempt in range(1, attempts + 1):
        try:
            return await run_once(agent, request, confirm=lambda _: True)
        except Exception as exc:  # noqa: BLE001 — мережа й ліміти безкоштовного рівня
            if attempt == attempts:
                raise
            print(f"  retry {attempt}/{attempts} after {type(exc).__name__}", flush=True)
            await asyncio.sleep(30 * attempt)
    raise AssertionError("unreachable")


async def main() -> None:
    from google.adk.models import Gemini
    from google.genai import types

    from app.agent import MODEL, build_workflow
    from app.baseline import build_solo_agent
    from app.nodes import render_report

    OUT.mkdir(exist_ok=True)
    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    requests = json.loads((HERE / "requests.json").read_text(encoding="utf-8"))
    for item in requests:
        for system, agent in (
            ("team", build_workflow(model)),
            ("solo", build_solo_agent(model)),
        ):
            path = OUT / f"{item['id']}_{system}.md"
            if path.exists():
                continue
            result = await run_with_retry(agent, item["request"])
            state = result["state"]
            if system == "solo":
                state = {
                    **state.get("solo", {}),
                    "request": item["request"],
                    "revisions": 1,
                    "stop_reason": "single call",
                }
            path.write_text(render_report(state), encoding="utf-8")
            print(f"saved {path}", flush=True)
            await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
