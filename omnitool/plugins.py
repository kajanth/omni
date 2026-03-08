from __future__ import annotations

from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
import json
import subprocess


@dataclass(frozen=True)
class PluginCommandSpec:
    plugin_name: str
    name: str
    description: str
    command: str


@dataclass(frozen=True)
class PluginSkillSpec:
    plugin_name: str
    name: str
    description: str
    instructions: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class PluginContextProviderSpec:
    plugin_name: str
    name: str
    description: str
    command: str


@dataclass(frozen=True)
class PluginHookSpec:
    plugin_name: str
    raw_hook: dict


@dataclass(frozen=True)
class PluginSpec:
    name: str
    description: str
    version: str
    source: str
    commands: tuple[PluginCommandSpec, ...]
    skills: tuple[PluginSkillSpec, ...]
    context_providers: tuple[PluginContextProviderSpec, ...]
    hooks: tuple[PluginHookSpec, ...]


def _normalize_name(name: str) -> str:
    return name.strip().lower().replace(" ", "-")


def _as_tags(raw: object) -> tuple[str, ...]:
    if isinstance(raw, list):
        return tuple(str(item).strip() for item in raw if str(item).strip())
    if isinstance(raw, str):
        return tuple(tag.strip() for tag in raw.split(",") if tag.strip())
    return ()


def _parse_plugin(payload: dict, source: str, fallback_name: str) -> PluginSpec:
    if not isinstance(payload, dict):
        raise ValueError("plugin manifest must be an object")

    name = _normalize_name(str(payload.get("name") or fallback_name))
    if not name:
        raise ValueError("plugin name is required")

    description = str(payload.get("description") or "")
    version = str(payload.get("version") or "0.0.0")

    commands: list[PluginCommandSpec] = []
    for idx, item in enumerate(payload.get("commands", [])):
        if not isinstance(item, dict):
            continue
        command_name = _normalize_name(str(item.get("name") or f"{name}.cmd-{idx + 1}"))
        command_shell = str(item.get("command") or "").strip()
        if not command_shell:
            continue
        commands.append(
            PluginCommandSpec(
                plugin_name=name,
                name=command_name,
                description=str(item.get("description") or ""),
                command=command_shell,
            )
        )

    skills: list[PluginSkillSpec] = []
    for idx, item in enumerate(payload.get("skills", [])):
        if not isinstance(item, dict):
            continue
        skill_name = _normalize_name(str(item.get("name") or f"{name}.skill-{idx + 1}"))
        instructions = str(item.get("instructions") or item.get("prompt") or "").strip()
        if not instructions:
            continue
        skills.append(
            PluginSkillSpec(
                plugin_name=name,
                name=skill_name,
                description=str(item.get("description") or ""),
                instructions=instructions,
                tags=_as_tags(item.get("tags")),
            )
        )

    providers: list[PluginContextProviderSpec] = []
    for idx, item in enumerate(payload.get("context_providers", [])):
        if not isinstance(item, dict):
            continue
        provider_name = _normalize_name(str(item.get("name") or f"{name}.ctx-{idx + 1}"))
        provider_command = str(item.get("command") or "").strip()
        if not provider_command:
            continue
        providers.append(
            PluginContextProviderSpec(
                plugin_name=name,
                name=provider_name,
                description=str(item.get("description") or ""),
                command=provider_command,
            )
        )

    hooks: list[PluginHookSpec] = []
    for item in payload.get("hooks", []):
        if isinstance(item, dict):
            hooks.append(PluginHookSpec(plugin_name=name, raw_hook=item))

    return PluginSpec(
        name=name,
        description=description,
        version=version,
        source=source,
        commands=tuple(commands),
        skills=tuple(skills),
        context_providers=tuple(providers),
        hooks=tuple(hooks),
    )


def _discover_file_plugins(plugins_dir: Path) -> list[PluginSpec]:
    if not plugins_dir.exists():
        return []

    found: list[PluginSpec] = []
    for path in sorted(plugins_dir.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            spec = _parse_plugin(payload, source=f"file:{path}", fallback_name=path.stem)
            found.append(spec)
        except Exception:
            continue
    return found


def _discover_entrypoint_plugins() -> list[PluginSpec]:
    found: list[PluginSpec] = []
    try:
        entry_points = metadata.entry_points(group="omni.plugins")
    except Exception:
        return found

    for ep in entry_points:
        try:
            loaded = ep.load()
            payload = loaded() if callable(loaded) else loaded
            spec = _parse_plugin(payload, source=f"entrypoint:{ep.value}", fallback_name=ep.name)
            found.append(spec)
        except Exception:
            continue
    return found


def load_plugins(plugins_dir: Path) -> list[PluginSpec]:
    merged: dict[str, PluginSpec] = {}
    for spec in _discover_entrypoint_plugins() + _discover_file_plugins(plugins_dir):
        merged[spec.name] = spec
    return sorted(merged.values(), key=lambda item: item.name)


def list_plugin_commands(plugins: list[PluginSpec]) -> list[PluginCommandSpec]:
    commands: list[PluginCommandSpec] = []
    for plugin in plugins:
        commands.extend(plugin.commands)
    return sorted(commands, key=lambda item: item.name)


def list_plugin_skills(plugins: list[PluginSpec]) -> list[PluginSkillSpec]:
    skills: list[PluginSkillSpec] = []
    for plugin in plugins:
        skills.extend(plugin.skills)
    return sorted(skills, key=lambda item: item.name)


def list_plugin_context_providers(plugins: list[PluginSpec]) -> list[PluginContextProviderSpec]:
    providers: list[PluginContextProviderSpec] = []
    for plugin in plugins:
        providers.extend(plugin.context_providers)
    return sorted(providers, key=lambda item: item.name)


def list_plugin_hooks(plugins: list[PluginSpec]) -> list[PluginHookSpec]:
    hooks: list[PluginHookSpec] = []
    for plugin in plugins:
        hooks.extend(plugin.hooks)
    return hooks


def find_plugin_command(plugins: list[PluginSpec], name: str) -> PluginCommandSpec:
    target = _normalize_name(name)
    for command in list_plugin_commands(plugins):
        if command.name == target:
            return command
    raise ValueError(f"unknown plugin command: {name}")


def run_plugin_command(command: PluginCommandSpec, args: list[str], stdin_text: str = "") -> str:
    shell_command = command.command
    if "{args}" in shell_command:
        shell_command = shell_command.replace("{args}", subprocess.list2cmdline(args))
    elif args:
        shell_command = f"{shell_command} {subprocess.list2cmdline(args)}"

    proc = subprocess.run(
        shell_command,
        shell=True,
        check=False,
        capture_output=True,
        text=True,
        input=stdin_text or None,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "plugin command failed").strip()
        raise RuntimeError(detail)
    return (proc.stdout or "").strip()
