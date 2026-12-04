"""Експеримент: команда агентів проти одного агента на тих самих запитах.

uv run python -m eval.run_experiment -> eval/results.csv
"""

import asyncio
import csv
import json
from pathlib import Path

from run_cli import run_once

HERE = Path(__file__).parent


def metrics(spec: dict, result: dict) -> dict:
    """Детерміновані ознаки якості результату + вартість."""
    resources = spec.get("resources") or {}
    errors = spec.get("errors") or {}
    security = spec.get("security") or {}
    verdict = spec.get("verdict") or {}
    endpoints = resources.get("endpoints") or []
    return {
        "endpoints": len(endpoints),
        "methods": len({e.get("method") for e in endpoints}),
        "endpoints_with_4xx": sum(
            1 for e in endpoints
            if any(400 <= c <= 599 for c in e.get("error_statuses") or [])
        ),
        "error_responses": len(errors.get("responses") or []),
        "security_rules": len(security.get("rules") or []),
        "high_risk_endpoints": len(
            [r for r in security.get("rules") or [] if r.get("risk") == "high"]
        ),
        "blockers": len(
            [f for f in verdict.get("findings") or [] if f.get("severity") == "blocker"]
        ),
        "decision": verdict.get("decision", "?"),
        "revisions": spec.get("revisions", 1),
        "stop_reason": spec.get("stop_reason", "single call"),
        "llm_calls": sum(result["llm_calls"].values()),
        "tokens": sum(result["tokens"].values()),
        "seconds": result["seconds"],
    }


async def run_with_retry(agent, request: str, attempts: int = 5) -> dict:
    """Повторює запуск на тимчасових відмовах моделі (429, 503)."""
    for attempt in range(1, attempts + 1):
        try:
            return await run_once(agent, request, confirm=lambda _: True)
        except Exception as exc:  # noqa: BLE001 — мережа й ліміти безкоштовного рівня
            if attempt == attempts:
                raise
            print(f"  retry {attempt}/{attempts} after {type(exc).__name__}: {exc}")
            await asyncio.sleep(30 * attempt)
    raise AssertionError("unreachable")


def write_rows(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def done_keys(path: Path) -> set[tuple[str, str]]:
    """Готові запуски: експеримент можна продовжити після відмови моделі."""
    if not path.exists():
        return set()
    with open(path, newline="", encoding="utf-8") as f:
        return {(row["id"], row["system"]) for row in csv.DictReader(f)}


async def experiment(team, solo, requests: list[dict], pause: float = 2.0) -> list[dict]:
    out = HERE / "results.csv"
    finished = done_keys(out)
    rows: list[dict] = []
    if finished:
        with open(out, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    for item in requests:
        for system, agent in (("team", team), ("solo", solo)):
            if (item["id"], system) in finished:
                continue
            result = await run_with_retry(agent, item["request"])
            state = result["state"]
            if system == "solo":
                state = state.get("solo") or {}
            rows.append({"id": item["id"], "system": system, **metrics(state, result)})
            write_rows(out, rows)  # зберігаємо після кожного запуску
            print(rows[-1])
        await asyncio.sleep(pause)  # пауза між запитами: ліміти безкоштовного рівня
    return rows


def main() -> None:
    from google.adk.models import Gemini
    from google.genai import types

    from app.agent import MODEL, build_workflow
    from app.baseline import build_solo_agent

    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    requests = json.loads((HERE / "requests.json").read_text(encoding="utf-8"))
    rows = asyncio.run(
        experiment(build_workflow(model), build_solo_agent(model), requests)
    )
    write_rows(HERE / "results.csv", rows)
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
