"""Базова лінія на підмінній моделі: один виклик і та сама структура даних."""

import asyncio

from run_cli import run_once
from tests.fixtures import APPROVE, ERRORS, REQUEST, RESOURCES, SECURITY
from tests.scripted import ScriptedLlm

from app.baseline import build_solo_agent

SOLO_MARKER = "You are a whole backend team in one person"


def test_solo_returns_the_same_structure_in_one_call():
    model = ScriptedLlm(
        model="scripted",
        script={
            SOLO_MARKER: [
                {
                    "resources": RESOURCES,
                    "errors": ERRORS,
                    "security": SECURITY,
                    "verdict": APPROVE,
                }
            ]
        },
    )
    result = asyncio.run(run_once(build_solo_agent(model), REQUEST))
    assert model.calls == [SOLO_MARKER]
    solo = result["state"]["solo"]
    assert solo["resources"]["endpoints"] == RESOURCES["endpoints"]
    assert solo["errors"] == ERRORS
    assert solo["verdict"] == APPROVE


def test_solo_agent_has_the_full_output_schema():
    agent = build_solo_agent("scripted")
    assert agent.name == "solo" and agent.output_key == "solo"
    fields = set(agent.output_schema.model_fields)
    assert fields == {"resources", "errors", "security", "verdict"}
