"""Сліпа ручна оцінка: готує перемішані звіти без рядків, що видають систему.

uv run python -m eval.blind_eval -> eval/blind/*.md і eval/blind/mapping.json
"""

import json
import random
import re
from pathlib import Path

HERE = Path(__file__).parent
RAW = HERE / "reports_raw"
OUT = HERE / "blind"
SEED = 20261204

DROP_SECTIONS = ("## Рішення", "## Зауваження", "## Порушення формату",
                 "## Підтвердження людини")


def strip_verdict(report: str) -> str:
    """Прибирає рішення, зауваження й підтвердження: усе, що видає автора."""
    kept: list[str] = []
    skip = False
    for line in report.splitlines():
        if any(line.startswith(h) for h in DROP_SECTIONS):
            skip = True
            continue
        if skip and line.startswith("## "):
            skip = False
        if not skip:
            kept.append(line)
    return "\n".join(kept).rstrip() + "\n"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    files = sorted(RAW.glob("*.md"))
    random.Random(SEED).shuffle(files)
    mapping: dict[str, str] = {}
    for number, path in enumerate(files, 1):
        blind = f"spec_{number:02d}.md"
        (OUT / blind).write_text(strip_verdict(path.read_text(encoding="utf-8")),
                                 encoding="utf-8")
        mapping[blind] = path.stem
    (OUT / "mapping.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(mapping, ensure_ascii=False))


if __name__ == "__main__":
    main()
