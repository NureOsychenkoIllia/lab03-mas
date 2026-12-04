"""Мультиагентна система «Команда специфікації REST API» на графі ADK 2.x."""

import os

from dotenv import load_dotenv
from google.adk import Workflow
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.genai import types

from .agents import build_agents
from .human import request_confirmation
from .nodes import assemble, format_check, gate, intake, publish, reject

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def build_workflow(model: BaseLlm | str) -> Workflow:
    a = build_agents(model)
    parts = JoinNode(name="parts")  # чекає на три паралельні гілки
    return Workflow(
        name="rest_api_team",
        max_concurrency=2,  # не більше двох агентів одночасно
        edges=[
            ("START", intake),
            (intake, {"ok": a["researcher"], "reject": reject}),
            # Дослідник бази знань ЛР 2 визначає обмеження зберігання даних
            (a["researcher"], a["designer"]),
            # Три агенти працюють паралельно від одного входу
            (a["designer"], (a["errors"], a["security"])),
            (a["errors"], parts),
            (a["security"], parts),
            (parts, assemble),
            (assemble, {"ok": format_check, "incomplete": reject}),
            (format_check, {"ok": a["reviewer"], "fix": a["designer"]}),
            (a["reviewer"], gate),
            (gate, {"revise": a["designer"], "publish": request_confirmation}),
            (request_confirmation, {"approved": publish, "rejected": reject}),
        ],
    )


root_agent = build_workflow(
    Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
)

app = App(root_agent=root_agent, name="app")
