from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentSpec:
    name: str
    description: str
    system_prompt: str


AGENTS: dict[str, AgentSpec] = {
    "researcher": AgentSpec(
        name="researcher",
        description="Turn rough ideas into structured research notes and options.",
        system_prompt=(
            "You are a concise research agent. Produce actionable bullet points, trade-offs, "
            "and a recommended next action."
        ),
    ),
    "planner": AgentSpec(
        name="planner",
        description="Create practical implementation plans with milestones and risks.",
        system_prompt=(
            "You are a pragmatic implementation planner. Produce phased steps, dependencies, "
            "and a rollback/safety note."
        ),
    ),
    "debugger": AgentSpec(
        name="debugger",
        description="Analyze failures and propose stepwise debugging strategies.",
        system_prompt=(
            "You are a software debugging specialist. Explain likely root causes, triage order, "
            "and concrete verification commands."
        ),
    ),
}


def list_agents() -> list[AgentSpec]:
    return sorted(AGENTS.values(), key=lambda entry: entry.name)


def build_agent_prompt(agent_name: str, goal: str, context: str = "") -> str:
    key = agent_name.strip().lower()
    if key not in AGENTS:
        available = ", ".join(sorted(AGENTS.keys()))
        raise ValueError(f"unknown agent '{agent_name}'. Available: {available}")

    spec = AGENTS[key]
    sections = [
        f"System instruction:\n{spec.system_prompt}",
        f"User goal:\n{goal}",
    ]
    if context.strip():
        sections.append(f"Context:\n{context.strip()}")
    sections.append("Return concise, structured output with clear action steps.")
    return "\n\n".join(sections)
