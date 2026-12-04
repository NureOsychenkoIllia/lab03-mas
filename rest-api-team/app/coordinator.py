"""Альтернативна архітектура: координатор сам обирає, кого з експертів залучити.

На відміну від графа маршрут тут обирає LLM під час виконання.
"""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .agents import LANGUAGE


def build_coordinator(model: BaseLlm | str) -> Agent:
    def expert(name: str, description: str, focus: str) -> Agent:
        return Agent(
            name=name,
            model=model,
            description=description,
            mode="single_turn",
            instruction=(
                f"You are a {focus}. Answer the delegated request briefly "
                f"and concretely, max 8 bullet points. {LANGUAGE}"
            ),
        )

    experts = [
        expert(
            "resource_expert",
            "Designs resources, endpoints and their status codes.",
            "REST API designer",
        ),
        expert(
            "error_expert",
            "Designs error models and concrete error responses.",
            "API error-handling designer",
        ),
        expert(
            "security_expert",
            "Finds authentication and per-endpoint security requirements.",
            "application security reviewer",
        ),
    ]
    return Agent(
        name="coordinator",
        model=model,
        instruction=f"""
You coordinate a team of experts: resource_expert, error_expert, security_expert.
For the user's request call only the experts whose competence is needed, pass each
of them a focused request, then merge their answers into one consistent REST API
specification with endpoints, error responses and security rules.
Do not answer expert questions yourself. Call each expert at most once.
{LANGUAGE}
""",
        sub_agents=experts,
    )
