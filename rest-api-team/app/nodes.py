"""Детерміновані вузли графа: перевірки і маршрутизація без LLM."""

import json
from typing import Any

from google.adk import Context, Event

MAX_REVISIONS = 3
MAX_REQUEST_CHARS = 2000
MIN_REQUEST_CHARS = 15
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def as_text(node_input: Any) -> str:
    """Перше повідомлення графа надходить як types.Content, а не рядок."""
    if hasattr(node_input, "parts"):
        return "".join(p.text or "" for p in node_input.parts or [])
    return str(node_input or "")


def intake(ctx: Context, node_input: Any) -> Event:
    """Перевіряє запит користувача і готує стан сесії."""
    text = as_text(node_input).strip()
    ctx.state["revisions"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []
    if len(text) < MIN_REQUEST_CHARS:
        return Event(
            route="reject",
            output=f"Опишіть ресурс щонайменше одним реченням ({MIN_REQUEST_CHARS}+ символів).",
        )
    if len(text) > MAX_REQUEST_CHARS:
        return Event(
            route="reject",
            output=f"Запит довший за {MAX_REQUEST_CHARS} символів; скоротіть його.",
        )
    ctx.state["request"] = text
    return Event(route="ok", output=text)


def spec_issues(spec: dict, request: str = "") -> list[str]:
    """Формальні вимоги до специфікації, які перевіряє код, а не модель."""
    issues: list[str] = []
    endpoints = spec.get("endpoints") or []
    if not 2 <= len(endpoints) <= 6:
        issues.append(f"Потрібно 2-6 ендпоінтів, отримано {len(endpoints)}.")
    names = [e.get("name") for e in endpoints]
    if len(names) != len(set(names)):
        issues.append("Назви ендпоінтів не унікальні.")
    pairs = [(e.get("method"), e.get("path")) for e in endpoints]
    if len(pairs) != len(set(pairs)):
        issues.append("Пара метод і шлях повторюється.")
    for i, endpoint in enumerate(endpoints, 1):
        label = endpoint.get("name") or f"#{i}"
        method = str(endpoint.get("method") or "")
        if method not in HTTP_METHODS:
            issues.append(f"Ендпоінт {label}: метод {method!r} не з переліку HTTP.")
        path = str(endpoint.get("path") or "")
        if not path.startswith("/"):
            issues.append(f"Ендпоінт {label}: шлях має починатися з /.")
        errors = [c for c in endpoint.get("error_statuses") or [] if 400 <= c <= 599]
        if not errors:
            issues.append(f"Ендпоінт {label}: немає жодної відповіді 4xx.")
        if not any(400 <= c <= 499 for c in errors):
            issues.append(f"Ендпоінт {label}: немає жодної відповіді саме 4xx.")
        if not 200 <= int(endpoint.get("success_status") or 0) <= 299:
            issues.append(f"Ендпоінт {label}: успішний код не з проміжку 2xx.")
        if method == "GET" and endpoint.get("request_fields"):
            issues.append(f"Ендпоінт {label}: GET не має мати поля тіла запиту.")
    return issues


def format_check(ctx: Context, node_input: Any) -> Event:
    """Guardrail після проєктувальників: невалідну збірку повертаємо без рев'ю."""
    ctx.state["revisions"] = ctx.state.get("revisions", 0) + 1
    spec = node_input or {}
    issues = spec_issues(spec, ctx.state.get("request", ""))
    if issues and ctx.state["revisions"] < MAX_REVISIONS:
        ctx.state["feedback"] = "Виправ формат: " + " ".join(issues)
        return Event(route="fix", output=issues)
    ctx.state["format_issues"] = issues
    return Event(route="ok", output=spec)


def gate(ctx: Context, node_input: Any) -> Event:
    """Рішення рев'юера + лічильник ітерацій -> куди йти далі."""
    verdict = node_input or {}
    if verdict.get("decision") == "APPROVE":
        ctx.state["stop_reason"] = "approved"
        return Event(route="publish", output=verdict)
    if ctx.state.get("revisions", 0) >= MAX_REVISIONS:
        ctx.state["stop_reason"] = "max_revisions"
        return Event(route="publish", output=verdict)
    ctx.state["feedback"] = "; ".join(
        f"{f.get('endpoint', '?')}: {f.get('fix', '')}"
        for f in verdict.get("findings", [])
    )
    return Event(route="revise", output=verdict)


def risky(verdict: dict) -> bool:
    """Чи потрібне підтвердження людини перед публікацією.

    Публікація без APPROVE, тобто після вичерпання ліміту редакцій, ---
    саме той випадок, коли машина віддає людині рішення, яке сама не
    наважилася прийняти. Відкриті blocker-зауваження теж вимагають людини.
    """
    approved = verdict.get("decision") == "APPROVE"
    blockers = [
        f for f in verdict.get("findings", []) if f.get("severity") == "blocker"
    ]
    return not approved or bool(blockers)


def render_report(state: dict) -> str:
    """Збирає підсумковий Markdown зі стану сесії."""
    plan = state.get("resources") or {}
    errors = state.get("errors") or {}
    security = state.get("security") or {}
    verdict = state.get("verdict") or {}
    endpoints = plan.get("endpoints") or []
    lines = [
        "# Специфікація REST API",
        "",
        f"**Запит:** {state.get('request', '')}",
        "",
        plan.get("overview", ""),
        "",
        f"## Ендпоінти ({len(endpoints)})",
    ]
    for endpoint in endpoints:
        lines += [
            "",
            f"### {endpoint.get('method')} {endpoint.get('path')} --- {endpoint.get('name')}",
            "",
            f"{endpoint.get('purpose', '')}",
            "",
            f"- Успіх: `{endpoint.get('success_status')}`",
            f"- Помилки: {', '.join(str(c) for c in endpoint.get('error_statuses', [])) or '---'}",
            f"- Автентифікація: {'потрібна' if endpoint.get('auth_required') else 'не потрібна'}",
            f"- Поля: {', '.join(endpoint.get('request_fields', [])) or '---'}",
        ]
    lines += ["", "## Модель помилок"]
    if errors.get("error_model"):
        lines += ["", f"Поля: {', '.join(errors['error_model'])}"]
    for response in errors.get("responses", []):
        lines += [
            "",
            f"- **{response.get('status')} {response.get('code')}**: {response.get('when')}",
            f"  Приклад: `{response.get('body')}`",
        ]
    lines += ["", "## Безпека", "", security.get("authentication", "")]
    for rule in security.get("rules", []):
        lines.append(
            f"- **{rule.get('endpoint')}** ({rule.get('risk')}): {rule.get('requirement')} "
            f"--- {rule.get('control')}"
        )
    knowledge = state.get("knowledge") or {}
    if knowledge.get("citations") or knowledge.get("constraints"):
        lines += ["", "## Обмеження з бази знань"]
        lines += [f"- {c}" for c in knowledge.get("constraints", [])]
        if knowledge.get("citations"):
            lines += ["", f"Джерела: {', '.join(knowledge['citations'])}"]
    lines += [
        "",
        "## Рішення",
        f"{verdict.get('decision', '?')} після {state.get('revisions', 0)} редакцій "
        f"(причина зупинки: {state.get('stop_reason', '?')}).",
    ]
    if verdict.get("findings"):
        lines += ["", "Зауваження:"]
        lines += [
            f"- **{f.get('severity')}** {f.get('endpoint')}: {f.get('problem')} --- {f.get('fix')}"
            for f in verdict["findings"]
        ]
    if state.get("format_issues"):
        lines += ["", "Порушення формату:"]
        lines += [f"- {issue}" for issue in state["format_issues"]]
    if state.get("human_decision"):
        lines += ["", f"Підтвердження людини: {state['human_decision']}."]
    return "\n".join(lines)


def publish(ctx: Context, node_input: Any) -> Event:
    report = render_report(ctx.state.to_dict())
    ctx.state["report"] = report
    return Event(message=report, output=report)


def reject(ctx: Context, node_input: Any) -> Event:
    ctx.state.setdefault("stop_reason", "rejected")
    return Event(message=f"Запит відхилено: {node_input}", output=None)


def assemble(ctx: Context, node_input: Any) -> Event:
    """Збирає вихід трьох паралельних агентів у специфікацію для перевірки.

    JoinNode приходить сюди лише як бар'єр: він віддає словник із виходами
    своїх безпосередніх попередників, а проєктувальник ресурсів у нього не
    входить. Тому всі три результати читаються зі стану за ключами
    ``output_key``, а словник бар'єра --- запасне джерело, якщо ключа немає.
    """
    parts = node_input if isinstance(node_input, dict) else {}
    resources = _load(ctx.state.get("resources") or parts.get("resource_designer"))
    errors = _load(ctx.state.get("errors") or parts.get("error_designer"))
    security = _load(ctx.state.get("security") or parts.get("security_reviewer"))
    if resources is None or errors is None or security is None:
        return Event(
            route="incomplete",
            output="Один із паралельних агентів не повернув результату.",
        )
    spec = {
        "overview": resources.get("overview", ""),
        "endpoints": resources.get("endpoints", []),
        "errors": errors,
        "security": security,
    }
    return Event(route="ok", output=spec)


def _load(value: Any) -> dict | None:
    """Вихід вузла може бути словником або рядком JSON."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            data = json.loads(value)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None
    return None
