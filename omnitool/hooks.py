from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os
import subprocess


@dataclass(frozen=True)
class HookSpec:
    name: str
    event: str
    phase: str
    command: str
    enabled: bool = True
    stop_on_error: bool = False
    timeout_seconds: int = 20


@dataclass(frozen=True)
class HookResult:
    name: str
    event: str
    phase: str
    command: str
    returncode: int
    stdout: str
    stderr: str


class HookExecutionError(RuntimeError):
    """Raised when a blocking hook fails."""


def _is_simple(value: object) -> bool:
    return isinstance(value, (str, int, float, bool)) or value is None


def _normalize_phase(phase: str) -> str:
    value = phase.strip().lower()
    if value in {"pre", "post", "both"}:
        return value
    return "both"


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


def _hook_matches(spec: HookSpec, event: str, phase: str) -> bool:
    if not spec.enabled:
        return False
    hook_phase = _normalize_phase(spec.phase)
    if hook_phase not in {phase, "both"}:
        return False
    return _matches_event(spec.event, event)


def _parse_hook(raw: dict, index: int) -> HookSpec:
    if not isinstance(raw, dict):
        raise ValueError(f"hook at index {index} must be an object")

    name = str(raw.get("name") or f"hook-{index + 1}").strip()
    event = str(raw.get("event") or "*").strip().lower()
    phase = str(raw.get("phase") or "both").strip().lower()
    command = str(raw.get("command") or "").strip()
    enabled = bool(raw.get("enabled", True))
    stop_on_error = bool(raw.get("stop_on_error", False))

    try:
        timeout_seconds = int(raw.get("timeout_seconds", 20))
    except (TypeError, ValueError):
        timeout_seconds = 20

    if timeout_seconds <= 0:
        timeout_seconds = 20

    if not command:
        raise ValueError(f"hook '{name}' has no command")

    if phase not in {"pre", "post", "both"}:
        phase = "both"

    return HookSpec(
        name=name,
        event=event or "*",
        phase=phase,
        command=command,
        enabled=enabled,
        stop_on_error=stop_on_error,
        timeout_seconds=timeout_seconds,
    )


def load_hooks(hooks_file: Path) -> list[HookSpec]:
    if not hooks_file.exists():
        return []

    try:
        raw = json.loads(hooks_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []

    items: list[dict]
    if isinstance(raw, dict) and isinstance(raw.get("hooks"), list):
        items = raw["hooks"]
    elif isinstance(raw, list):
        items = raw
    else:
        return []

    return load_hooks_from_items(items)


def load_hooks_from_items(items: list[dict]) -> list[HookSpec]:
    hooks: list[HookSpec] = []
    for idx, item in enumerate(items):
        try:
            hooks.append(_parse_hook(item, idx))
        except ValueError:
            continue
    return hooks


def scaffold_hooks_file(hooks_file: Path) -> Path:
    hooks_file.parent.mkdir(parents=True, exist_ok=True)
    if hooks_file.exists():
        raise ValueError(f"hooks file already exists: {hooks_file}")

    sample = {
        "profile": "sre-engineering-generic-v1",
        "notes": [
            "All hooks are intentionally disabled by default.",
            "Enable only hooks you trust in your environment.",
            "Set stop_on_error=true only for strict policy checks.",
        ],
        "hooks": [
            {
                "name": "audit-all-pre",
                "event": "*",
                "phase": "pre",
                "command": (
                    "python -c \"import os,pathlib,datetime;"
                    "p=pathlib.Path.home()/'.omni'/'hook_audit.log';"
                    "p.parent.mkdir(parents=True,exist_ok=True);"
                    "line='{} phase={} event={} status={}\\n'.format("
                    "datetime.datetime.utcnow().isoformat(),"
                    "os.getenv('OMNI_HOOK_PHASE',''),"
                    "os.getenv('OMNI_HOOK_EVENT',''),"
                    "os.getenv('OMNI_HOOK_STATUS',''));"
                    "p.open('a',encoding='utf-8').write(line)\""
                ),
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "audit-all-post",
                "event": "*",
                "phase": "post",
                "command": (
                    "python -c \"import os,pathlib,datetime;"
                    "p=pathlib.Path.home()/'.omni'/'hook_audit.log';"
                    "p.parent.mkdir(parents=True,exist_ok=True);"
                    "line='{} phase={} event={} status={}\\n'.format("
                    "datetime.datetime.utcnow().isoformat(),"
                    "os.getenv('OMNI_HOOK_PHASE',''),"
                    "os.getenv('OMNI_HOOK_EVENT',''),"
                    "os.getenv('OMNI_HOOK_STATUS',''));"
                    "p.open('a',encoding='utf-8').write(line)\""
                ),
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "record-failures",
                "event": "*",
                "phase": "post",
                "command": (
                    "python -c \"import os,pathlib,datetime;"
                    "s=os.getenv('OMNI_HOOK_STATUS','0');"
                    "p=pathlib.Path.home()/'.omni'/'hook_failures.log';"
                    "p.parent.mkdir(parents=True,exist_ok=True);"
                    "(p.open('a',encoding='utf-8').write('{} event={} status={}\\n'.format("
                    "datetime.datetime.utcnow().isoformat(),"
                    "os.getenv('OMNI_HOOK_EVENT',''),s)) if s!='0' else None)\""
                ),
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "log-ai-ask",
                "event": "ai.ask",
                "phase": "pre",
                "command": "echo [%DATE% %TIME%] running ai.ask >> %USERPROFILE%\\.omni\\hook_ai.log",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "log-ai-pick",
                "event": "ai.pick",
                "phase": "pre",
                "command": "echo [%DATE% %TIME%] running ai.pick >> %USERPROFILE%\\.omni\\hook_ai.log",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "notify-skill-failure",
                "event": "skills.run",
                "phase": "post",
                "command": "if not \"%OMNI_HOOK_STATUS%\"==\"0\" echo skill run failed with status %OMNI_HOOK_STATUS%",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "record-skill-runs",
                "event": "skills.run",
                "phase": "post",
                "command": "echo [%DATE% %TIME%] %OMNI_HOOK_EVENT% status=%OMNI_HOOK_STATUS% >> %USERPROFILE%\\.omni\\hook_skills.log",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "record-agent-runs",
                "event": "agents.run",
                "phase": "post",
                "command": "echo [%DATE% %TIME%] %OMNI_HOOK_EVENT% status=%OMNI_HOOK_STATUS% >> %USERPROFILE%\\.omni\\hook_agents.log",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "record-mcp-calls",
                "event": "mcp.call",
                "phase": "post",
                "command": "echo [%DATE% %TIME%] mcp.call status=%OMNI_HOOK_STATUS% >> %USERPROFILE%\\.omni\\hook_mcp.log",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "guard-mcp-dangerous-tools",
                "event": "mcp.call",
                "phase": "pre",
                "command": (
                    "python -c \"import os,json,sys;"
                    "ctx=json.loads(os.getenv('OMNI_HOOK_CONTEXT','{}'));"
                    "danger={'delete_file','delete_directory','run_shell','shell_exec'};"
                    "tool=str(ctx.get('tool_name','')).lower();"
                    "sys.exit(1 if tool in danger else 0)\""
                ),
                "enabled": False,
                "stop_on_error": True,
                "timeout_seconds": 10,
            },
            {
                "name": "guard-ai-token-budget",
                "event": "ai.*",
                "phase": "pre",
                "command": (
                    "python -c \"import os,json,sys;"
                    "ctx=json.loads(os.getenv('OMNI_HOOK_CONTEXT','{}'));"
                    "v=ctx.get('max_tokens',0);"
                    "limit=2000;"
                    "sys.exit(0 if not isinstance(v,int) or v<=limit else 1)\""
                ),
                "enabled": False,
                "stop_on_error": True,
                "timeout_seconds": 10,
            },
            {
                "name": "guard-empty-goal-for-agents-skills",
                "event": "agents.run",
                "phase": "pre",
                "command": (
                    "python -c \"import os,json,sys;"
                    "ctx=json.loads(os.getenv('OMNI_HOOK_CONTEXT','{}'));"
                    "goal=str(ctx.get('goal','')).strip();"
                    "sys.exit(0 if goal else 1)\""
                ),
                "enabled": False,
                "stop_on_error": True,
                "timeout_seconds": 10,
            },
            {
                "name": "guard-empty-goal-for-skills",
                "event": "skills.run",
                "phase": "pre",
                "command": (
                    "python -c \"import os,json,sys;"
                    "ctx=json.loads(os.getenv('OMNI_HOOK_CONTEXT','{}'));"
                    "goal=str(ctx.get('goal','')).strip();"
                    "sys.exit(0 if goal else 1)\""
                ),
                "enabled": False,
                "stop_on_error": True,
                "timeout_seconds": 10,
            },
            {
                "name": "post-fzf-nonzero-alert",
                "event": "fzf.*",
                "phase": "post",
                "command": "if not \"%OMNI_HOOK_STATUS%\"==\"0\" echo fzf flow exited with status %OMNI_HOOK_STATUS%",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
            {
                "name": "post-tools-nonzero-alert",
                "event": "tools.run",
                "phase": "post",
                "command": "if not \"%OMNI_HOOK_STATUS%\"==\"0\" echo tools.run failed with status %OMNI_HOOK_STATUS%",
                "enabled": False,
                "stop_on_error": False,
                "timeout_seconds": 10,
            },
        ],
    }

    hooks_file.write_text(json.dumps(sample, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return hooks_file


def run_hooks(
    hooks: list[HookSpec],
    *,
    event: str,
    phase: str,
    context: dict | None = None,
    status: int | None = None,
) -> list[HookResult]:
    current_phase = phase.strip().lower()
    if current_phase not in {"pre", "post"}:
        raise ValueError("phase must be pre or post")

    hook_context = context or {}
    safe_context = {
        key: value
        for key, value in hook_context.items()
        if isinstance(key, str) and (_is_simple(value) or isinstance(value, list) or isinstance(value, dict))
    }

    results: list[HookResult] = []
    for spec in hooks:
        if not _hook_matches(spec, event, current_phase):
            continue

        env = os.environ.copy()
        env["OMNI_HOOK_NAME"] = spec.name
        env["OMNI_HOOK_EVENT"] = event
        env["OMNI_HOOK_PHASE"] = current_phase
        env["OMNI_HOOK_STATUS"] = "" if status is None else str(status)
        env["OMNI_HOOK_CONTEXT"] = json.dumps(safe_context, ensure_ascii=True)

        try:
            proc = subprocess.run(
                spec.command,
                shell=True,
                check=False,
                text=True,
                capture_output=True,
                timeout=spec.timeout_seconds,
                env=env,
            )
            returncode = proc.returncode
            stdout = (proc.stdout or "").strip()
            stderr = (proc.stderr or "").strip()
        except subprocess.TimeoutExpired as exc:
            returncode = 124
            stdout = ((exc.stdout or "") if isinstance(exc.stdout, str) else "").strip()
            stderr = ((exc.stderr or "") if isinstance(exc.stderr, str) else "").strip() or "hook timed out"

        result = HookResult(
            name=spec.name,
            event=event,
            phase=current_phase,
            command=spec.command,
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )
        results.append(result)

        if returncode != 0 and spec.stop_on_error:
            raise HookExecutionError(
                f"hook '{spec.name}' failed for {event}/{current_phase} with code {returncode}: {stderr or stdout}"
            )

    return results
