"""Людина в циклі: підтвердження публікації ризикової специфікації."""

from collections.abc import Generator
from typing import Any

from google.adk import Context, Event
from google.adk.tools.tool_confirmation import ToolConfirmation
from google.adk.workflow import node
from google.adk.workflow.utils._workflow_hitl_utils import (
    apply_confirmation_resume,
    create_confirmation_request_input,
)

from .nodes import risky

SCHEMA = ToolConfirmation


def build_question(ctx: Context) -> str:
    security = ctx.state.get("security") or {}
    verdict = ctx.state.get("verdict") or {}
    high = [
        r.get("endpoint") for r in security.get("rules", []) if r.get("risk") == "high"
    ]
    blockers = [
        f for f in verdict.get("findings", []) if f.get("severity") == "blocker"
    ]
    return (
        f"Публікувати специфікацію? Рішення рев'юера: {verdict.get('decision')}, "
        f"відкритих blocker-зауважень: {len(blockers)}, "
        f"ендпоінтів із високим ризиком: {len(high)} ({', '.join(high) or '---'}), "
        f"редакцій: {ctx.state.get('revisions', 0)}."
    )


# rerun_on_resume: після відповіді людини вузол виконується ще раз і бачить
# її у ctx.tool_confirmation. Без цього відповідь стала б виходом вузла,
# а маршрут approved/rejected ніхто б не обрав.
@node(name="request_confirmation", rerun_on_resume=True)
def request_confirmation(ctx: Context, node_input: Any) -> Generator[Any, None, None]:
    """Ставить паузу для людини, коли публікація ризикована.

    Підтвердження приходить у ``ctx.resume_inputs`` після перезапуску вузла:
    вузол бачить відповідь людини тим самим викликом і повертає маршрут.
    """
    verdict = node_input or {}
    if not risky(verdict):
        ctx.state["human_decision"] = "не потрібне"
        yield Event(route="approved", output=verdict)
        return
    if not apply_confirmation_resume(ctx):
        yield create_confirmation_request_input(
            node_path=ctx.node_path,
            tool_name="publish_specification",
            args={
                "decision": verdict.get("decision"),
                "revisions": ctx.state.get("revisions", 0),
            },
            hint=build_question(ctx),
            confirmation_payload={"findings": verdict.get("findings", [])},
        )
        return
    confirmed = bool(ctx.tool_confirmation and ctx.tool_confirmation.confirmed)
    ctx.state["human_decision"] = "підтверджено" if confirmed else "відхилено"
    if not confirmed:
        ctx.state["stop_reason"] = "rejected_by_human"
        yield Event(route="rejected", output=verdict)
        return
    yield Event(route="approved", output=verdict)
