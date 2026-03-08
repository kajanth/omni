from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import subprocess

from omnitool.plugins import PluginSpec, list_plugin_context_providers


@dataclass(frozen=True)
class ContextProviderInfo:
    name: str
    source: str
    description: str


def _run_shell(command: str) -> str:
    proc = subprocess.run(command, shell=True, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "command failed").strip()
        raise RuntimeError(detail)
    return (proc.stdout or "").strip()


def list_builtin_context_providers() -> list[ContextProviderInfo]:
    return [
        ContextProviderInfo("stdin", "builtin", "Use piped stdin text as context."),
        ContextProviderInfo("file", "builtin", "Load context text from a file path."),
        ContextProviderInfo("env", "builtin", "Load context text from environment variable value."),
        ContextProviderInfo("git-diff", "builtin", "Use `git diff --no-color` output as context."),
        ContextProviderInfo("git-changed-files", "builtin", "Use changed file names as context."),
        ContextProviderInfo("command", "builtin", "Run a command and use stdout as context."),
    ]


def list_context_providers(plugins: list[PluginSpec]) -> list[ContextProviderInfo]:
    providers = list_builtin_context_providers()
    for item in list_plugin_context_providers(plugins):
        providers.append(
            ContextProviderInfo(
                name=item.name,
                source=f"plugin:{item.plugin_name}",
                description=item.description or "Plugin context provider",
            )
        )
    return sorted(providers, key=lambda entry: entry.name)


def collect_context(
    provider_name: str,
    *,
    args: list[str],
    stdin_text: str,
    plugins: list[PluginSpec],
) -> str:
    provider = provider_name.strip().lower()

    if provider == "stdin":
        return stdin_text.strip()

    if provider == "file":
        if not args:
            raise ValueError("file provider requires a path argument")
        path = Path(args[0]).expanduser()
        return path.read_text(encoding="utf-8").strip()

    if provider == "env":
        if not args:
            raise ValueError("env provider requires an environment variable name")
        return os.environ.get(args[0], "").strip()

    if provider == "git-diff":
        return _run_shell("git diff --no-color")

    if provider == "git-changed-files":
        return _run_shell("git diff --name-only --relative HEAD")

    if provider == "command":
        if not args:
            raise ValueError("command provider requires a shell command argument")
        return _run_shell(" ".join(args))

    for plugin_provider in list_plugin_context_providers(plugins):
        if plugin_provider.name == provider:
            command = plugin_provider.command
            if "{args}" in command:
                command = command.replace("{args}", subprocess.list2cmdline(args))
            elif args:
                command = f"{command} {subprocess.list2cmdline(args)}"
            return _run_shell(command)

    raise ValueError(f"unknown context provider: {provider_name}")
