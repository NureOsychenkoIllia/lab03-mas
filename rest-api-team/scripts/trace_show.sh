#!/usr/bin/env bash
# Показує трасування запуску: час, автор, вузол з номером запуску і маршрут.
set -euo pipefail
python3 - "$1" <<'PY'
import json, sys

data = json.load(open(sys.argv[1]))
print(f"{'t, s':>7} {'author':<19}{'node':<24}{'route':<10}")
for step in data["trace"]:
    route = "-" if step["route"] is None else str(step["route"])
    print(f"{step['t']:>7} {step['author']:<19}{step['node']:<24}{route:<10}")
print(
    f"\nllm_calls: {data['llm_calls']}, "
    f"tokens: {sum(data['tokens'].values())}, time: {data['seconds']} s"
)
PY
