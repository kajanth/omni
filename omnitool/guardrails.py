from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class GuardrailRule:
    name: str
    event: str
    action: str
    message: str
    conditions: tuple[dict, ...]
    mode: str = "all"
    enabled: bool = True


@dataclass(frozen=True)
class GuardrailDecision:
    allowed: bool
    denied_by: tuple[str, ...]
    warnings: tuple[str, ...]


def _matches_event(config_event: str, event: str) -> bool:
    configured = config_event.strip().lower()
    current = event.strip().lower()
    if configured in {"*", "all", "any"}:
        return True
    if configured == current:
        return True
    if configured.endswith(".*"):
        prefix = configured[:-2]
        return current.startswith(prefix + ".") or current == prefix
    return False


def _parse_rule(raw: dict, index: int) -> GuardrailRule:
    if not isinstance(raw, dict):
        raise ValueError(f"guardrail rule at index {index} must be object")

    name = str(raw.get("name") or f"rule-{index + 1}").strip()
    event = str(raw.get("event") or "*").strip().lower()
    action = str(raw.get("action") or "deny").strip().lower()
    message = str(raw.get("message") or f"guardrail {name} triggered").strip()
    mode = str(raw.get("mode") or "all").strip().lower()
    enabled = bool(raw.get("enabled", True))

    conditions_raw = raw.get("conditions", [])
    conditions: tuple[dict, ...]
    if isinstance(conditions_raw, list):
        conditions = tuple(item for item in conditions_raw if isinstance(item, dict))
    else:
        conditions = ()

    if action not in {"deny", "warn", "allow"}:
        action = "deny"
    if mode not in {"all", "any"}:
        mode = "all"

    return GuardrailRule(
        name=name,
        event=event,
        action=action,
        message=message,
        conditions=conditions,
        mode=mode,
        enabled=enabled,
    )


def load_guardrails(guardrails_file: Path) -> list[GuardrailRule]:
    if not guardrails_file.exists():
        return []

    try:
        payload = json.loads(guardrails_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []

    items: list
    if isinstance(payload, dict) and isinstance(payload.get("rules"), list):
        items = payload["rules"]
    elif isinstance(payload, list):
        items = payload
    else:
        return []

    rules: list[GuardrailRule] = []
    for idx, item in enumerate(items):
        try:
            rules.append(_parse_rule(item, idx))
        except ValueError:
            continue
    return rules


def scaffold_guardrails_file(guardrails_file: Path) -> Path:
    guardrails_file.parent.mkdir(parents=True, exist_ok=True)
    if guardrails_file.exists():
        raise ValueError(f"guardrails file already exists: {guardrails_file}")

    sample = {
        "rules": [
            {
                "name": "deny-dangerous-mcp-delete",
                "event": "mcp.call",
                "action": "deny",
                "message": "Dangerous MCP delete tool is blocked by default.",
                "mode": "all",
                "enabled": True,
                "conditions": [
                    {"field": "tool_name", "op": "in", "value": ["delete_file", "delete_directory"]}
                ],
            },
            {
                "name": "deny-excessive-ai-tokens",
                "event": "ai.*",
                "action": "deny",
                "message": "Requested max_tokens exceeds allowed limit (2000).",
                "mode": "all",
                "enabled": True,
                "conditions": [{"field": "max_tokens", "op": "gt", "value": 2000}],
            },
            {
                "name": "warn-high-temperature",
                "event": "ai.*",
                "action": "warn",
                "message": "High temperature can reduce deterministic output quality.",
                "mode": "all",
                "enabled": True,
                "conditions": [{"field": "temperature", "op": "gt", "value": 0.8}],
            },
        ]
    }

    guardrails_file.write_text(json.dumps(sample, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return guardrails_file


def _get_field(context: dict, field: str):
    parts = [part for part in field.split(".") if part]
    current = context
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _check_condition(context: dict, condition: dict) -> bool:
    field = str(condition.get("field") or "").strip()
    op = str(condition.get("op") or "eq").strip().lower()
    expected = condition.get("value")

    if not field:
        return False

    actual = _get_field(context, field)

    if op == "exists":
        return actual is not None
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "gt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual > expected
    if op == "gte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual >= expected
    if op == "lt":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual < expected
    if op == "lte":
        return isinstance(actual, (int, float)) and isinstance(expected, (int, float)) and actual <= expected
    if op == "in":
        return isinstance(expected, list) and actual in expected
    if op == "not_in":
        return isinstance(expected, list) and actual not in expected
    if op == "contains":
        if isinstance(actual, str) and isinstance(expected, str):
            return expected in actual
        if isinstance(actual, list):
            return expected in actual
        return False
    return False


def evaluate_guardrails(rules: list[GuardrailRule], *, event: str, context: dict) -> GuardrailDecision:
    denied_by: list[str] = []
    warnings: list[str] = []

    for rule in rules:
        if not rule.enabled:
            continue
        if not _matches_event(rule.event, event):
            continue

        checks = [_check_condition(context, condition) for condition in rule.conditions]
        matched = all(checks) if rule.mode == "all" else any(checks)
        if not checks:
            matched = True

        if not matched:
            continue

        if rule.action == "deny":
            denied_by.append(f"{rule.name}: {rule.message}")
        elif rule.action == "warn":
            warnings.append(f"{rule.name}: {rule.message}")

    return GuardrailDecision(allowed=not denied_by, denied_by=tuple(denied_by), warnings=tuple(warnings))
