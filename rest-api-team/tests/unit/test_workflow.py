"""Тести оркестрації графа на підмінній моделі."""

import asyncio

from app.agent import build_workflow
from app.nodes import MAX_REVISIONS
from run_cli import run_once
from tests.fixtures import (
    APPROVE,
    ERRORS,
    KNOWLEDGE,
    REQUEST,
    RESOURCES,
    REVISE,
    SECURITY,
)
from tests.scripted import ScriptedLlm

RESEARCHER = "backend researcher with access to the team's Obsidian knowledge base"
DESIGNER = "REST API designer in a backend team"
ERRORS_AGENT = "API error-handling designer"
SECURITY_AGENT = "application security reviewer"
REVIEWER = "API team lead"


def run(script: dict, confirm=lambda _: True) -> tuple[dict, ScriptedLlm]:
    model = ScriptedLlm(model="scripted", script=script)
    result = asyncio.run(run_once(build_workflow(model), REQUEST, confirm))
    return result, model


def happy(**overrides) -> dict:
    script = {
        RESEARCHER: [KNOWLEDGE],
        DESIGNER: [RESOURCES],
        ERRORS_AGENT: [ERRORS],
        SECURITY_AGENT: [SECURITY],
        REVIEWER: [APPROVE],
    }
    script.update(overrides)
    return script


def test_approved_on_first_round():
    result, model = run(happy())
    state = result["state"]
    assert state["stop_reason"] == "approved"
    assert state["revisions"] == 1
    assert "## Модель помилок" in state["report"]
    assert "### POST /api/v1/leases" in state["report"]
    assert sorted(model.calls) == sorted(
        [RESEARCHER, DESIGNER, ERRORS_AGENT, SECURITY_AGENT, REVIEWER]
    )
    assert state["human_decision"] == "не потрібне"


def test_researcher_output_reaches_the_designer():
    result, model = run(happy())
    state = result["state"]
    assert state["knowledge"]["citations"][0].startswith("[[")
    nodes = [step["node"] for step in result["trace"]]
    assert nodes.index("kb_researcher@1") < nodes.index("resource_designer@1")


def test_agents_run_in_parallel_after_one_input():
    result, _ = run(happy())
    nodes = [step["node"] for step in result["trace"]]
    assert nodes.index("resource_designer@1") < nodes.index("error_designer@1")
    assert nodes.index("resource_designer@1") < nodes.index("security_reviewer@1")
    assert nodes.index("parts@1") > nodes.index("error_designer@1")
    assert nodes.index("parts@1") > nodes.index("security_reviewer@1")


def test_revise_loop_then_approve():
    result, model = run(happy(**{REVIEWER: [REVISE, APPROVE]}))
    state = result["state"]
    assert state["revisions"] == 2
    assert state["stop_reason"] == "approved"
    assert model.calls.count(REVIEWER) == 2
    assert model.calls.count(DESIGNER) == 2


def test_loop_is_bounded():
    result, model = run(happy(**{REVIEWER: [REVISE]}))
    state = result["state"]
    assert state["stop_reason"] == "max_revisions"
    assert model.calls.count(REVIEWER) == MAX_REVISIONS
    assert state["revisions"] == MAX_REVISIONS
    assert state["human_decision"] == "підтверджено"


def test_bad_format_goes_back_without_reviewers():
    bad = {**RESOURCES, "endpoints": RESOURCES["endpoints"][:1]}
    result, model = run(happy(**{DESIGNER: [bad, RESOURCES]}))
    state = result["state"]
    assert model.calls.count(RESEARCHER) == 1
    assert model.calls[1:4] == [DESIGNER, ERRORS_AGENT, SECURITY_AGENT]
    assert model.calls[4:7] == [DESIGNER, ERRORS_AGENT, SECURITY_AGENT]
    assert model.calls.count(REVIEWER) == 1
    assert state["revisions"] == 2
    assert state["stop_reason"] == "approved"


def test_short_request_is_rejected_without_llm():
    model = ScriptedLlm(model="scripted", script={})
    result = asyncio.run(run_once(build_workflow(model), "логін"))
    assert model.calls == []
    assert result["state"]["stop_reason"] == "rejected"
    assert any("Запит відхилено" in step["text"] for step in result["trace"])
