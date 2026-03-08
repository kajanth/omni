from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import re


@dataclass(frozen=True)
class FlowStep:
    name: str
    kind: str
    action: str
    args: dict


@dataclass(frozen=True)
class FlowSpec:
    name: str
    description: str
    source: Path
    steps: tuple[FlowStep, ...]


def _normalize_name(value: str) -> str:
    return value.strip().lower().replace(" ", "-")


def _parse_step(raw: dict, index: int) -> FlowStep:
    if not isinstance(raw, dict):
        raise ValueError(f"flow step at index {index} must be object")

    name = str(raw.get("name") or f"step-{index + 1}").strip()
    kind = str(raw.get("kind") or "tool").strip().lower()
    action = str(raw.get("action") or "").strip()
    args = raw.get("args", {})
    if not isinstance(args, dict):
        args = {}

    if not action:
        raise ValueError(f"flow step '{name}' has no action")

    return FlowStep(name=name, kind=kind, action=action, args=args)


def _parse_flow(path: Path, payload: dict) -> FlowSpec:
    if not isinstance(payload, dict):
        raise ValueError("flow file must be object")

    name = _normalize_name(str(payload.get("name") or path.stem))
    description = str(payload.get("description") or "")
    raw_steps = payload.get("steps", [])
    if not isinstance(raw_steps, list):
        raw_steps = []

    steps: list[FlowStep] = []
    for idx, item in enumerate(raw_steps):
        try:
            steps.append(_parse_step(item, idx))
        except ValueError:
            continue

    if not steps:
        raise ValueError(f"flow {name} has no valid steps")

    return FlowSpec(name=name, description=description, source=path, steps=tuple(steps))


def load_flows(flows_dir: Path) -> list[FlowSpec]:
    if not flows_dir.exists():
        return []

    found: list[FlowSpec] = []
    for path in sorted(flows_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            found.append(_parse_flow(path, payload))
        except Exception:
            continue
    return found


def get_flow(flows_dir: Path, name: str) -> FlowSpec:
    target = _normalize_name(name)
    for flow in load_flows(flows_dir):
        if flow.name == target:
            return flow
    raise ValueError(f"unknown flow: {name}")


def scaffold_flow(flows_dir: Path, name: str, description: str = "") -> Path:
    normalized = _normalize_name(name)
    if not normalized:
        raise ValueError("flow name is required")

    flows_dir.mkdir(parents=True, exist_ok=True)
    path = flows_dir / f"{normalized}.json"
    if path.exists():
        raise ValueError(f"flow already exists: {path}")

    payload = {
        "name": normalized,
        "description": description or "Composable omni flow",
        "steps": [
            {
                "name": "collect_diff",
                "kind": "context",
                "action": "git-diff",
                "args": {},
            },
            {
                "name": "summarize_change_risk",
                "kind": "skill",
                "action": "change-risk-assessment",
                "args": {
                    "goal": "Assess deployment risk from the current diff",
                    "provider": "bedrock",
                },
            },
            {
                "name": "print_result",
                "kind": "tool",
                "action": "json-pretty",
                "args": {
                    "input": "{{last_output}}"
                },
            },
        ],
    }

    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return path


def render_templates(value, state: dict):
    if isinstance(value, str):
        pattern = re.compile(r"\{\{\s*([a-zA-Z0-9_\-.]+)\s*\}\}")

        def repl(match):
            key = match.group(1)
            item = state.get(key, "")
            return str(item)

        return pattern.sub(repl, value)

    if isinstance(value, list):
        return [render_templates(item, state) for item in value]

    if isinstance(value, dict):
        return {key: render_templates(item, state) for key, item in value.items()}

    return value
