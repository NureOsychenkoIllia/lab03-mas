"""Базова лінія: один агент виконує роботу всієї команди за один виклик."""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .agents import LANGUAGE, REQUEST_RULE, generation_config
from .schemas import SoloSpec


def build_solo_agent(model: BaseLlm | str) -> Agent:
    return Agent(
        name="solo",
        model=model,
        description="Whole API team in one agent: resources, errors, security, verdict.",
        instruction=f"""
You are a whole backend team in one person.
{REQUEST_RULE}
For the request produce, in one answer:
1) as a REST API designer: an overview and 2-6 endpoints with a unique name, an
   absolute path, exactly one HTTP method, a purpose, request fields, one 2xx code,
   the failure codes (at least one 4xx) and whether auth is required;
2) as an error-handling designer: the shared error-model fields and at least 4
   error responses with status, code, condition and an example body;
3) as a security reviewer: how callers authenticate, and at least one rule per
   endpoint with risk, requirement and control;
4) as the team lead: APPROVE, or REVISE with at most 5 concrete findings.
{LANGUAGE}
""",
        output_schema=SoloSpec,
        generate_content_config=generation_config(model),
        output_key="solo",
    )
