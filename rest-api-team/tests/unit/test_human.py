"""Людина в циклі: пауза на ризиковій публікації і два наслідки відповіді."""

import asyncio

from app.agent import build_workflow
from run_cli import run_once
from tests.fixtures import ERRORS, KNOWLEDGE, REQUEST, RESOURCES, REVISE, SECURITY
from tests.scripted import ScriptedLlm


def run(reviewer_replies: list, approved: bool) -> tuple[dict, list[str]]:
    model = ScriptedLlm(
        model="scripted",
        script={
            "backend researcher with access to the team's Obsidian knowledge base": [
                KNOWLEDGE
            ],
            "REST API designer in a backend team": [RESOURCES],
            "API error-handling designer": [ERRORS],
            "application security reviewer": [SECURITY],
            "API team lead": reviewer_replies,
        },
    )
    questions: list[str] = []

    def confirm(message: str) -> bool:
        questions.append(message)
        return approved

    result = asyncio.run(run_once(build_workflow(model), REQUEST, confirm))
    return result, questions


def test_risky_publication_pauses_for_human():
    result, questions = run([REVISE], approved=True)
    assert len(questions) == 1
    assert "Публікувати специфікацію?" in questions[0]
    human = [step for step in result["trace"] if step["author"] == "human"]
    assert len(human) == 1 and human[0]["route"] == "approved"
    assert result["state"]["human_decision"] == "підтверджено"
    assert result["state"]["report"]


def test_human_rejection_stops_before_publication():
    result, questions = run([REVISE], approved=False)
    assert len(questions) == 1
    state = result["state"]
    assert state["human_decision"] == "відхилено"
    assert state["stop_reason"] == "rejected_by_human"
    assert "report" not in state


def test_approved_spec_skips_human():
    result, questions = run([{"decision": "APPROVE", "findings": []}], approved=True)
    assert questions == []
    assert result["state"]["human_decision"] == "не потрібне"
    assert result["state"]["stop_reason"] == "approved"
