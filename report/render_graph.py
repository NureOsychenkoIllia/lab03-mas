"""Малює граф системи з того самого об'єкта Workflow, що й запускається."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "rest-api-team"
sys.path.insert(0, str(ROOT))

from app.agent import build_workflow  # noqa: E402

OUT = Path(__file__).parent / "image"
SHAPES = {"function": "box", "agent": "ellipse", "join": "diamond"}
FILLS = {"agent": "#dbeafe", "function": "#dcfce7", "join": "#fef9c3"}
DASHED = {"reject", "revise", "fix", "incomplete", "rejected"}


def kind(node) -> str:
    name = type(node).__name__
    if name == "JoinNode":
        return "join"
    return "function" if name == "FunctionNode" else "agent"


def main() -> None:
    graph = build_workflow("scripted").graph
    lines = [
        "digraph rest_api_team {",
        "  rankdir=TB;",
        '  node [fontname="Helvetica", fontsize=11, style=filled];',
        '  edge [fontname="Helvetica", fontsize=9];',
    ]
    for node in graph.nodes:
        shape, fill = SHAPES[kind(node)], FILLS[kind(node)]
        lines.append(f'  "{node.name}" [shape={shape}, fillcolor="{fill}"];')
    for edge in graph.edges:
        label = f' [label="{edge.route}"]' if edge.route else ""
        style = " [style=dashed]" if edge.route in DASHED else ""
        lines.append(f'  "{edge.from_node.name}" -> "{edge.to_node.name}"{label}{style};')
    lines.append("}")
    source = OUT / "graph.dot"
    source.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import subprocess

    subprocess.run(
        ["dot", "-Tpng", "-Gdpi=140", str(source), "-o", str(OUT / "graph.png")],
        check=True,
    )
    print(f"written {OUT / 'graph.png'}")


if __name__ == "__main__":
    main()
