"""LLM-агенти команди. Модель передається параметром: у тестах її підміняють."""

import os

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm
from google.genai import types
from pydantic import BaseModel, Field

from .knowledge import load_search
from .schemas import ErrorPlan, ResourcePlan, SecurityPlan, Verdict

# Локальна модель спершу пише міркування, і вони теж витрачають ліміт токенів
LOCAL_OUTPUT_TOKENS = int(os.getenv("LOCAL_MAX_OUTPUT_TOKENS", "4096"))


def generation_config(model: BaseLlm | str) -> types.GenerateContentConfig | None:
    """Бюджет токенів для локального бекенду; Gemini бере типовий."""
    if isinstance(model, BaseLlm):
        return types.GenerateContentConfig(max_output_tokens=LOCAL_OUTPUT_TOKENS)
    return None


LANGUAGE = (
    "Write all text values in Ukrainian; keep HTTP methods, paths, status codes "
    "and JSON keys in English."
)

REQUEST_RULE = """The user's feature request is given as input.
Stay within it: do not invent resources, fields or business rules that the request
does not imply; list such gaps as assumptions instead of facts."""


class KnowledgeNotes(BaseModel):
    """Вихід агента-дослідника: нотатки ЛР 2, на які спирається специфікація."""

    citations: list[str] = Field(
        description="Obsidian links of the notes used, e.g. [[Теорема CAP#Визначення]]"
    )
    constraints: list[str] = Field(
        description="Data-storage constraints from the notes that the API must respect"
    )


def build_agents(model: BaseLlm | str) -> dict[str, Agent]:
    researcher = Agent(
        name="kb_researcher",
        model=model,
        description="Finds data-storage constraints for the request in the lab-2 notes.",
        instruction=f"""
You are a backend researcher with access to the team's Obsidian knowledge base
about NoSQL and distributed data (lab 2).
The user's feature request is given as input.
Call search_knowledge about the data the request implies: consistency, replication,
partitioning, key design. Base every constraint on the returned fragments only.
A constraint is a fact taken from a fragment, never a restatement of these
instructions and never a domain name: name the guarantee and the data it applies to.
Keep the subject of the request: a note may illustrate a guarantee with another
domain (a cart, a feed); that example is not a requirement.
If search_knowledge returns NOT_FOUND, return empty lists instead of guessing.
Cite the notes you used as Obsidian links exactly as the fragments give them.
{LANGUAGE}
""",
        tools=[load_search()],
        output_schema=KnowledgeNotes,
        generate_content_config=generation_config(model),
        output_key="knowledge",
    )
    designer = Agent(
        name="resource_designer",
        model=model,
        description="Designs the resource model and the endpoint list of a REST API.",
        instruction=f"""
You are a REST API designer in a backend team.
{REQUEST_RULE}
Constraints from the team's knowledge base (empty when nothing was found):
{{knowledge?}}
Those constraints describe storage guarantees, not the subject of the API: the
notes illustrate them with other domains (carts, feeds, stock), and those
examples are not requirements. Design the resources named in the request only;
use a constraint solely to choose its consistency and replication behaviour.
Produce:
1) an overview: the resource model and the base path, two sentences;
2) 2-6 endpoints covering the request. For each endpoint give a unique snake_case
   name, an absolute path, exactly one HTTP method, a one-sentence purpose,
   request fields as "name: type" strings, one 2xx success code and the list of
   failure codes (at least one 4xx for every endpoint), and whether a caller must
   be authenticated.
Use GET only for reads and never give GET a request body. Use POST to create,
PUT or PATCH to update, DELETE to remove.
{LANGUAGE}
""",
        output_schema=ResourcePlan,
        generate_content_config=generation_config(model),
        output_key="resources",
    )
    errors = Agent(
        name="error_designer",
        model=model,
        description="Designs one shared error model with concrete error responses.",
        instruction=f"""
You are an API error-handling designer.
The endpoint list designed by your colleague is given as input.
Produce:
1) error_model: the fields every error body has, as "name: type" strings;
2) at least 4 error responses. Each has an HTTP 4xx or 5xx status, a stable
   snake_case code, the condition that produces it, and an example JSON body.
Cover the failure modes the endpoints already declare: not found, validation,
conflict, auth failure. Do not design new endpoints.
{LANGUAGE}
""",
        output_schema=ErrorPlan,
        generate_content_config=generation_config(model),
        output_key="errors",
    )
    security = Agent(
        name="security_reviewer",
        model=model,
        description="Reviews authentication and per-endpoint security controls.",
        instruction=f"""
You are an application security reviewer.
The endpoint list designed by your colleague is given as input.
Produce:
1) authentication: one sentence on how callers authenticate;
2) at least one rule per endpoint: the endpoint name, a risk level, the
   requirement that must hold and a concrete control (token check, rate limit,
   audit log, ownership check).
Only rules that follow from these endpoints; no generic advice lists.
{LANGUAGE}
""",
        output_schema=SecurityPlan,
        generate_content_config=generation_config(model),
        output_key="security",
    )
    reviewer = Agent(
        name="api_reviewer",
        model=model,
        description="Accepts the specification or sends it back with findings.",
        instruction=f"""
You are the API team lead. Decide whether the specification is ready to publish.

Resource plan: {{resources}}
Error model: {{errors}}
Security plan: {{security}}

Feedback from the previous review (empty on the first round): {{feedback?}}

Return APPROVE only if every endpoint has exactly one method from the allowed list,
at least one 4xx response, and a security rule; and the error model covers the
declared failure codes.
Otherwise return REVISE with at most 5 findings, each with a concrete fix.
Mark a finding as blocker only when publishing the specification as is would
produce a contract a client cannot implement.
{LANGUAGE}
""",
        output_schema=Verdict,
        generate_content_config=generation_config(model),
        output_key="verdict",
    )
    return {
        "researcher": researcher,
        "designer": designer,
        "errors": errors,
        "security": security,
        "reviewer": reviewer,
    }
