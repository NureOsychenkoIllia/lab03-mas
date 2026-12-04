"""Координатор: делегування, яке обирає модель (тут --- сценарій)."""

import asyncio
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from app.coordinator import build_coordinator
from run_cli import run_once

REQUEST = "Які ендпоінти і які правила безпеки потрібні для оренди речей?"


class CallingLlm(BaseLlm):
    """Координатор викликає error_expert, експерт відповідає, координатор підсумовує."""

    turn: int = 0

    async def generate_content_async(
        self, req, stream=False
    ) -> AsyncGenerator[LlmResponse, None]:
        instruction = str(req.config.system_instruction or "")
        if "API error-handling designer" in instruction:
            part = types.Part(text="- 409 item_unavailable для зайнятої речі")
        elif self.turn == 0:
            self.turn += 1
            part = types.Part(
                function_call=types.FunctionCall(
                    name="error_expert",
                    args={"request": "Які помилки має повертати оренда?"},
                )
            )
        else:
            part = types.Part(text="Підсумок: 409 item_unavailable для зайнятої речі.")
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def test_coordinator_delegates_to_one_expert():
    result = asyncio.run(
        run_once(build_coordinator(CallingLlm(model="scripted")), REQUEST)
    )
    authors = [step["author"] for step in result["trace"]]
    assert "error_expert" in authors
    assert "resource_expert" not in authors and "security_expert" not in authors
    assert result["trace"][-1]["text"].startswith("Підсумок")


def test_experts_are_single_turn():
    coordinator = build_coordinator("scripted")
    assert {agent.name for agent in coordinator.sub_agents} == {
        "resource_expert",
        "error_expert",
        "security_expert",
    }
    assert all(agent.mode == "single_turn" for agent in coordinator.sub_agents)
