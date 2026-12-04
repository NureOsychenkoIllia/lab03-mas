"""Порівняння координатора з графом: три запити в трьох повторах.

uv run python -m eval.run_coordinator -> eval/coordinator.csv
"""

import asyncio
import csv
import json
from pathlib import Path

from run_cli import run_once

HERE = Path(__file__).parent
REPEATS = 3
IDS = ("R1", "R3", "R5")


def summarize(result: dict) -> dict:
    text = result["trace"][-1]["text"] if result["trace"] else ""
    authors = [step["author"] for step in result["trace"]]
    experts = [a for a in authors if a.endswith("_expert")]
    return {
        "experts_called": len(experts),
        "expert_names": ",".join(experts) or "---",
        "llm_calls": sum(result["llm_calls"].values()),
        "tokens": sum(result["tokens"].values()),
        "seconds": result["seconds"],
        "answer_chars": len(text),
        "checks": any(word in text.lower() for word in ("4xx", "401", "409", "403")),
    }


async def run_with_retry(agent, request: str, attempts: int = 5) -> dict:
    """Повторює запуск на тимчасових відмовах моделі (429, 503)."""
    for attempt in range(1, attempts + 1):
        try:
            return await run_once(agent, request, confirm=lambda _: True)
        except Exception as exc:
            if attempt == attempts:
                raise
            print(f"  retry {attempt}/{attempts} after {type(exc).__name__}")
            await asyncio.sleep(30 * attempt)
    raise AssertionError("unreachable")


async def main() -> None:
    from google.adk.models import Gemini
    from google.genai import types

    from app.agent import MODEL, build_workflow
    from app.coordinator import build_coordinator

    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    requests = {
        item["id"]: item
        for item in json.loads((HERE / "requests.json").read_text(encoding="utf-8"))
    }
    rows = []
    for request_id in IDS:
        request = requests[request_id]["request"]
        for repeat in range(1, REPEATS + 1):
            for system, agent in (
                ("graph", build_workflow(model)),
                ("coordinator", build_coordinator(model)),
            ):
                result = await run_with_retry(agent, request)
                rows.append(
                    {
                        "id": request_id,
                        "repeat": repeat,
                        "system": system,
                        **summarize(result),
                    }
                )
                print(rows[-1])
                await asyncio.sleep(3)
    with open(HERE / "coordinator.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    asyncio.run(main())
