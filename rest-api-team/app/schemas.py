"""Контракти даних між агентами: кожен LLM-агент повертає JSON за схемою."""

from typing import Literal

from pydantic import BaseModel, Field

# Методи, з яких детермінований вузол обирає метод ендпоінта
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]

Risk = Literal["low", "medium", "high"]
Severity = Literal["blocker", "major", "minor"]


class Endpoint(BaseModel):
    """Один ендпоінт специфікації: ресурс, метод, успішна й помилкові відповіді."""

    name: str = Field(description="Machine-readable name, snake_case, e.g. list_leases")
    path: str = Field(
        description="Absolute path starting with /, e.g. /api/v1/leases/{id}"
    )
    method: HttpMethod = Field(
        description="Exactly one HTTP method from the allowed list"
    )
    purpose: str = Field(
        description="One sentence: what the endpoint does for the client"
    )
    request_fields: list[str] = Field(
        description="Request body or query fields as 'name: type' strings; empty for GET"
    )
    success_status: int = Field(
        ge=200, le=299, description="2xx status code on success"
    )
    error_statuses: list[int] = Field(
        description="Status codes the endpoint returns on failure; at least one 4xx"
    )
    auth_required: bool = Field(description="True if a caller must be authenticated")


class ResourcePlan(BaseModel):
    """Вихід агента-проєктувальника ресурсів."""

    overview: str = Field(
        description="Two sentences: the resource model and its base path"
    )
    endpoints: list[Endpoint] = Field(
        description="2-6 endpoints that cover the request"
    )


class ErrorResponse(BaseModel):
    """Одна помилкова відповідь у спільній моделі помилок."""

    status: int = Field(ge=400, le=599, description="HTTP status code of the error")
    code: str = Field(description="Stable error code, snake_case, e.g. lease_not_found")
    when: str = Field(description="Condition that produces this error")
    body: str = Field(description="Example JSON body of the response")


class ErrorPlan(BaseModel):
    """Вихід агента-проєктувальника помилок."""

    error_model: list[str] = Field(
        description="Fields every error body has, as 'name: type' strings"
    )
    responses: list[ErrorResponse] = Field(
        description="Error responses referenced by the endpoints; at least one 4xx"
    )


class SecurityRule(BaseModel):
    """Одна вимога безпеки, прив'язана до ендпоінта."""

    endpoint: str = Field(description="Name of the endpoint the rule applies to")
    risk: Risk = Field(description="How damaging a breach of this endpoint is")
    requirement: str = Field(description="What must hold, e.g. 'owner only'")
    control: str = Field(
        description="Concrete mechanism: token check, rate limit, audit log"
    )


class SecurityPlan(BaseModel):
    """Вихід агента-рев'юера безпеки."""

    authentication: str = Field(description="One sentence: how callers authenticate")
    rules: list[SecurityRule] = Field(description="One rule per endpoint at least")


class Finding(BaseModel):
    """Одне зауваження рев'юера до зібраної специфікації."""

    severity: Severity = Field(description="blocker stops publication, minor does not")
    endpoint: str = Field(description="Endpoint name the finding refers to")
    problem: str = Field(description="What is wrong, in one sentence")
    fix: str = Field(description="Concrete change that removes the finding")


class Verdict(BaseModel):
    """Рішення рев'юера: публікувати чи повернути на доопрацювання."""

    decision: Literal["APPROVE", "REVISE"] = Field(
        description="APPROVE only when there are no blocker findings"
    )
    findings: list[Finding] = Field(description="At most 5 findings, blocker first")


class SoloSpec(BaseModel):
    """Базова лінія: та сама структура даних за один виклик моделі."""

    resources: ResourcePlan
    errors: ErrorPlan
    security: SecurityPlan
    verdict: Verdict
