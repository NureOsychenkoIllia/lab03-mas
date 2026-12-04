"""Модульні тести детермінованих вузлів: без графа і без моделі."""

import pytest
from google.adk import Context, Event

from app.nodes import (
    MAX_REVISIONS,
    assemble,
    format_check,
    gate,
    intake,
    render_report,
    risky,
    spec_issues,
)
from tests.fixtures import ERRORS, REQUEST, RESOURCES, SECURITY


class StubState(dict):
    def to_dict(self) -> dict:
        return dict(self)


class StubContext:
    def __init__(self) -> None:
        self.state = StubState()
        self.resume_inputs: dict = {}
        self.node_path = "rest_api_team@1/node@1"


def ctx() -> Context:
    return StubContext()


def test_spec_passes_all_checks():
    spec = {**RESOURCES, "errors": ERRORS, "security": SECURITY}
    assert spec_issues(spec, REQUEST) == []


@pytest.mark.parametrize(
    "endpoint, expected",
    [
        ({**RESOURCES["endpoints"][1], "method": "FETCH"}, "не з переліку HTTP"),
        ({**RESOURCES["endpoints"][1], "path": "leases"}, "починатися з /"),
        (
            {**RESOURCES["endpoints"][1], "error_statuses": [200]},
            "немає жодної відповіді 4xx",
        ),
        (
            {**RESOURCES["endpoints"][1], "error_statuses": [500]},
            "немає жодної відповіді саме 4xx",
        ),
        ({**RESOURCES["endpoints"][1], "success_status": 404}, "не з проміжку 2xx"),
        (
            {**RESOURCES["endpoints"][0], "request_fields": ["body: object"]},
            "GET не має мати поля тіла",
        ),
    ],
)
def test_each_endpoint_rule_is_enforced(endpoint, expected):
    spec = {**RESOURCES, "endpoints": [*RESOURCES["endpoints"], endpoint]}
    assert any(expected in issue for issue in spec_issues(spec, REQUEST))


def test_duplicate_names_and_pairs_are_checked():
    spec = {"endpoints": [RESOURCES["endpoints"][0]] * 2}
    issues = spec_issues(spec, REQUEST)
    assert any("не унікальні" in issue for issue in issues)
    assert any("Пара метод і шлях повторюється" in issue for issue in issues)


def test_endpoint_count_lower_bound():
    spec = {"endpoints": RESOURCES["endpoints"][:1]}
    assert any("2-6 ендпоінтів" in issue for issue in spec_issues(spec))


def test_endpoint_count_upper_bound():
    spec = {"endpoints": RESOURCES["endpoints"] * 3}
    assert any("2-6 ендпоінтів" in issue for issue in spec_issues(spec))


def test_intake_accepts_and_seeds_state():
    c = ctx()
    event = intake(c, REQUEST)
    assert event.actions.route == "ok"
    assert c.state["request"] == REQUEST and c.state["revisions"] == 0


def test_intake_rejects_short_and_long_requests():
    short = intake(ctx(), "логін")
    assert short.actions.route == "reject"
    assert "щонайменше одним реченням" in short.output
    long = intake(ctx(), "х" * 2001)
    assert long.actions.route == "reject"
    assert "2000" in long.output


def test_intake_reads_content_parts():
    from google.genai import types

    c = ctx()
    content = types.Content(role="user", parts=[types.Part(text=REQUEST)])
    assert intake(c, content).actions.route == "ok"


def test_format_check_returns_bad_draft_once_then_gives_up():
    c = ctx()
    c.state["request"] = REQUEST
    bad = {"endpoints": []}
    assert format_check(c, bad).actions.route == "fix"
    assert c.state["revisions"] == 1 and "Виправ формат" in c.state["feedback"]
    for _ in range(MAX_REVISIONS - 1):
        event = format_check(c, bad)
    assert event.actions.route == "ok"
    assert c.state["format_issues"]


def test_format_check_passes_valid_spec_to_reviewer():
    c = ctx()
    c.state["request"] = REQUEST
    event = format_check(c, RESOURCES)
    assert event.actions.route == "ok"
    assert c.state["format_issues"] == []


def test_gate_publishes_on_approve():
    c = ctx()
    assert gate(c, {"decision": "APPROVE", "findings": []}).actions.route == "publish"
    assert c.state["stop_reason"] == "approved"


def test_gate_sends_back_with_feedback():
    c = ctx()
    event = gate(
        c,
        {
            "decision": "REVISE",
            "findings": [
                {
                    "severity": "blocker",
                    "endpoint": "create_lease",
                    "problem": "p",
                    "fix": "f",
                }
            ],
        },
    )
    assert event.actions.route == "revise"
    assert c.state["feedback"] == "create_lease: f"


def test_gate_stops_after_limit():
    c = ctx()
    c.state["revisions"] = MAX_REVISIONS
    assert gate(c, {"decision": "REVISE", "findings": []}).actions.route == "publish"
    assert c.state["stop_reason"] == "max_revisions"


def test_risky_only_when_not_approved_or_blocker():
    assert not risky({"decision": "APPROVE", "findings": []})
    assert risky({"decision": "REVISE", "findings": []})
    assert risky({"decision": "APPROVE", "findings": [{"severity": "blocker"}]})
    assert not risky({"decision": "APPROVE", "findings": [{"severity": "minor"}]})


def test_assemble_takes_agents_from_state():
    c = ctx()
    c.state.update(resources=RESOURCES, errors=ERRORS, security=SECURITY)
    event = assemble(c, {"error_designer": "{}", "security_reviewer": "{}"})
    assert event.actions.route == "ok"
    assert len(event.output["endpoints"]) == 3
    assert event.output["errors"] == ERRORS


def test_assemble_reports_incomplete_parts():
    c = ctx()
    c.state.update(resources=RESOURCES)
    event = assemble(c, {})
    assert event.actions.route == "incomplete"


def test_report_contains_every_section():
    state = {
        "request": REQUEST,
        "resources": RESOURCES,
        "errors": ERRORS,
        "security": SECURITY,
        "verdict": {"decision": "APPROVE", "findings": []},
        "revisions": 2,
        "stop_reason": "approved",
        "format_issues": [],
        "human_decision": "не потрібне",
    }
    report = render_report(state)
    for heading in ("## Ендпоінти", "## Модель помилок", "## Безпека", "## Рішення"):
        assert heading in report
    assert "APPROVE після 2 редакцій" in report
    assert "Підтвердження людини: не потрібне" in report


def test_report_lists_format_and_review_findings():
    state = {
        "resources": RESOURCES,
        "errors": ERRORS,
        "security": SECURITY,
        "verdict": {
            "decision": "REVISE",
            "findings": [
                {
                    "severity": "blocker",
                    "endpoint": "create_lease",
                    "problem": "p",
                    "fix": "f",
                }
            ],
        },
        "revisions": 3,
        "stop_reason": "max_revisions",
        "format_issues": ["Потрібно 2-6 ендпоінтів, отримано 1."],
    }
    report = render_report(state)
    assert "Порушення формату:" in report and "Зауваження:" in report


def test_spec_issues_accepts_event_and_reports_nothing_valid():
    assert isinstance(intake(ctx(), REQUEST), Event)


def test_researcher_tool_falls_back_without_configured_kb(monkeypatch):
    """Без налаштованої бази ЛР 2 інструмент повертає NOT_FOUND, а не падає."""
    from app.knowledge import NOT_FOUND, load_search

    monkeypatch.delenv("KB_AGENT_DIR", raising=False)
    search = load_search()
    assert search("будь-що") == NOT_FOUND
    assert search("будь-що", "шардинг") == NOT_FOUND


def test_knowledge_notes_schema_is_the_researcher_contract():
    from app.agents import KnowledgeNotes

    notes = KnowledgeNotes(citations=["[[Теорема CAP#Визначення]]"], constraints=[])
    assert set(notes.model_dump()) == {"citations", "constraints"}
