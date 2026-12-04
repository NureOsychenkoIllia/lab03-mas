#!/usr/bin/env bash
# Показує трасування запуску: автор, вузол з номером запуску і обраний маршрут.
set -euo pipefail
python3 - "$1" <<'PY'
import json, sys

data = json.load(open(sys.argv[1]))
print(f"{'author':<20}{'node':<26}{'route':<10}text")
for step in data["trace"]:
    text = step["text"].replace("\n", " ")[:34]
    route = "-" if step["route"] is None else step["route"]
    print(f"{step['author']:<20}{step['node']:<26}{route:<10}{text}")
print(
    f"\nllm_calls: {data['llm_calls']}, "
    f"tokens: {sum(data['tokens'].values())}, time: {data['seconds']} s"
)
PY
