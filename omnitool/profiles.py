from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import json

from omnitool.config import AppConfig


@dataclass(frozen=True)
class ProfileSpec:
    name: str
    description: str
    source: Path
    overrides: dict


def load_profiles(profiles_dir: Path) -> list[ProfileSpec]:
    if not profiles_dir.exists():
        return []

    profiles: list[ProfileSpec] = []
    for path in sorted(profiles_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue

        name = str(payload.get("name") or path.stem).strip().lower()
        if not name:
            continue
        description = str(payload.get("description") or "")
        overrides = payload.get("overrides", {})
        if not isinstance(overrides, dict):
            overrides = {}

        profiles.append(ProfileSpec(name=name, description=description, source=path, overrides=overrides))

    return profiles


def get_profile(profiles_dir: Path, name: str) -> ProfileSpec:
    target = name.strip().lower()
    for profile in load_profiles(profiles_dir):
        if profile.name == target:
            return profile
    raise ValueError(f"unknown profile: {name}")


def scaffold_profile(profiles_dir: Path, name: str, description: str = "") -> Path:
    normalized = name.strip().lower().replace(" ", "-")
    if not normalized:
        raise ValueError("profile name is required")

    profiles_dir.mkdir(parents=True, exist_ok=True)
    path = profiles_dir / f"{normalized}.json"
    if path.exists():
        raise ValueError(f"profile already exists: {path}")

    payload = {
        "name": normalized,
        "description": description or "Custom omni profile",
        "overrides": {
            "default_provider": "bedrock",
            "default_context_providers": ["git-diff", "git-changed-files"],
            "guardrails_file": "~/.omni/guardrails.json",
            "hooks_file": "~/.omni/hooks.json",
        },
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return path


def _expand_path(value: object) -> Path | None:
    if not isinstance(value, str):
        return None
    if not value.strip():
        return None
    return Path(value).expanduser()


def apply_profile(config: AppConfig, profile: ProfileSpec) -> AppConfig:
    updates = {}

    for field in [
        "default_provider",
        "default_mcp_server",
        "bedrock_model",
        "aws_region",
        "aws_profile",
    ]:
        value = profile.overrides.get(field)
        if isinstance(value, str) and value.strip():
            updates[field] = value.strip()

    list_value = profile.overrides.get("default_context_providers")
    if isinstance(list_value, list):
        updates["default_context_providers"] = tuple(str(item).strip() for item in list_value if str(item).strip())

    for field in [
        "skills_dir",
        "hooks_file",
        "guardrails_file",
        "plugins_dir",
        "flows_dir",
        "profiles_dir",
    ]:
        maybe = _expand_path(profile.overrides.get(field))
        if maybe is not None:
            updates[field] = maybe

    if not updates:
        return config
    return replace(config, **updates)
