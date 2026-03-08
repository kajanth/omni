from __future__ import annotations
# PYTHON_ARGCOMPLETE_OK

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

try:
    import argcomplete
except ImportError:  # pragma: no cover - optional dependency at runtime
    argcomplete = None

from omnitool.agents import build_agent_prompt, list_agents
from omnitool.ai import make_provider
from omnitool.builtin_tools import list_tools, run_tool
from omnitool.config import bootstrap_data_dir, load_config, load_mcp_servers
from omnitool.context_providers import collect_context, list_context_providers
from omnitool.flows import get_flow, load_flows, render_templates, scaffold_flow
from omnitool.fzf_runner import FzfError, collect_files, collect_from_command, run_fzf
from omnitool.guardrails import evaluate_guardrails, load_guardrails, scaffold_guardrails_file
from omnitool.history import append_history, load_history
from omnitool.hooks import HookExecutionError, load_hooks, load_hooks_from_items, run_hooks, scaffold_hooks_file
from omnitool.mcp_client import MCPError, MCPStdioClient
from omnitool.plugins import (
    find_plugin_command,
    list_plugin_commands,
    list_plugin_hooks,
    list_plugin_skills,
    load_plugins,
    run_plugin_command,
)
from omnitool.profiles import apply_profile, get_profile, load_profiles, scaffold_profile
from omnitool.skills import (
    SkillSpec,
    build_skill_prompt,
    execute_skill_command,
    get_skill,
    list_skills,
    scaffold_skill,
    scaffold_skill_with_options,
)

PROVIDER_CHOICES = ["gemini", "claude", "bedrock"]
COMPLETION_SHELL_CHOICES = ["bash", "zsh"]


def _stderr(message: str) -> None:
    print(message, file=sys.stderr)


def _read_stdin_text() -> str:
    if sys.stdin.isatty():
        return ""
    return sys.stdin.read()


def _read_stdin_lines() -> list[str]:
    raw = _read_stdin_text()
    return [line for line in raw.splitlines() if line.strip()]


def _collect_candidates(args: argparse.Namespace, stdin_lines: list[str]) -> list[str]:
    if getattr(args, "from_cmd", None):
        return collect_from_command(args.from_cmd)
    if getattr(args, "from_files", False):
        return collect_files(Path.cwd())
    return stdin_lines


def _safe_extract_json(payload: str) -> dict | None:
    payload = payload.strip()
    if not payload:
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{[\s\S]*\}", payload)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _resolve_mcp_server(raw_server: str | None, config_default: str | None, servers: dict[str, str]) -> str:
    selected = (raw_server or config_default or "").strip()
    if not selected:
        raise ValueError(
            "No MCP server configured. Use --server or set OMNI_MCP_SERVER, "
            "or add entries to ~/.omni/mcp_servers.json"
        )
    return servers.get(selected, selected)


def _normalize_name(value: str) -> str:
    return value.strip().lower().replace(" ", "-")


def _get_config(args: argparse.Namespace):
    config = getattr(args, "_config", None)
    return config if config is not None else load_config()


def _get_plugins(args: argparse.Namespace):
    plugins = getattr(args, "_plugins", None)
    if plugins is not None:
        return plugins
    config = _get_config(args)
    return load_plugins(config.plugins_dir)


def _resolve_skill(config, plugins, skill_name: str) -> SkillSpec:
    try:
        return get_skill(config.skills_dir, skill_name, additional_dirs=config.extra_skills_dirs)
    except ValueError:
        target = _normalize_name(skill_name)
        for plugin_skill in list_plugin_skills(plugins):
            if plugin_skill.name == target:
                return SkillSpec(
                    name=plugin_skill.name,
                    description=plugin_skill.description,
                    instructions=plugin_skill.instructions,
                    tags=plugin_skill.tags,
                    source=f"plugin:{plugin_skill.plugin_name}",
                    path=None,
                )
        raise


def _to_jsonable(value: object) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list):
        if all(isinstance(item, (str, int, float, bool)) or item is None for item in value):
            return value
        return [str(item) for item in value]
    if isinstance(value, dict):
        output: dict[str, object] = {}
        for key, item in value.items():
            output[str(key)] = _to_jsonable(item)
        return output
    return str(value)


def _build_hook_context(args: argparse.Namespace, event_name: str) -> dict:
    payload: dict[str, object] = {
        "event": event_name,
        "group": getattr(args, "group", None),
        "cwd": str(Path.cwd()),
        "argv": sys.argv[1:],
    }
    for key, value in vars(args).items():
        if key == "func" or key.startswith("_"):
            continue
        payload[key] = _to_jsonable(value)
    return payload


def _infer_event_name(args: argparse.Namespace) -> str:
    parts: list[str] = []
    group = getattr(args, "group", None)
    if isinstance(group, str) and group.strip():
        parts.append(group.strip())

    command_keys = [
        "fzf_command",
        "ai_command",
        "tools_command",
        "agents_command",
        "skills_command",
        "mcp_command",
        "hooks_command",
        "plugins_command",
        "context_command",
        "profiles_command",
        "guardrails_command",
        "flow_command",
    ]
    for key in command_keys:
        value = getattr(args, key, None)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())

    return ".".join(parts) if parts else "unknown"


def _filter_completion_values(prefix: str, values: list[str]) -> list[str]:
    normalized = sorted({value for value in values if value})
    if not prefix:
        return normalized
    return [value for value in normalized if value.startswith(prefix)]


def _profile_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        names = [profile.name for profile in load_profiles(config.profiles_dir)]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _skill_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        plugin_skills = list_plugin_skills(load_plugins(config.plugins_dir))
        names = [
            skill.name
            for skill in list_skills(
                config.skills_dir,
                include_builtin=True,
                additional_dirs=config.extra_skills_dirs,
            )
        ]
        names.extend(skill.name for skill in plugin_skills)
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _tool_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        names = [name for name, _ in list_tools()]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _agent_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        names = [agent.name for agent in list_agents()]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _mcp_server_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        names = list(load_mcp_servers(config.mcp_servers_file).keys())
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _plugin_command_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        commands = list_plugin_commands(load_plugins(config.plugins_dir))
        names = [command.name for command in commands]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _context_provider_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        providers = list_context_providers(load_plugins(config.plugins_dir))
        names = [provider.name for provider in providers]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _flow_name_completer(prefix: str, **kwargs) -> list[str]:  # noqa: ARG001
    try:
        config = load_config()
        names = [flow.name for flow in load_flows(config.flows_dir)]
    except Exception:  # noqa: BLE001
        names = []
    return _filter_completion_values(prefix, names)


def _report_hook_failures(results: list) -> None:
    for result in results:
        if result.returncode == 0:
            continue
        detail = result.stderr or result.stdout or "no output"
        _stderr(f"hook '{result.name}' failed with code {result.returncode}: {detail}")


def cmd_completion(args: argparse.Namespace) -> int:
    if argcomplete is None:
        _stderr("argcomplete is not installed. Install dependencies and retry.")
        return 2

    script = argcomplete.shellcode(
        ["omni"],
        shell=args.shell,
        use_defaults=not args.no_defaults,
    )
    print(script)
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    config = _get_config(args)
    results = bootstrap_data_dir(config, overwrite=args.overwrite)

    if args.as_json:
        payload = {
            key: {
                "path": str(path),
                "status": state,
            }
            for key, (path, state) in results.items()
        }
        print(json.dumps(payload, indent=2, ensure_ascii=True))
        return 0

    print("omni bootstrap status")
    for key, (path, state) in results.items():
        print(f"{key}\t{state}\t{path}")

    print("\nRecommended env vars: GEMINI_API_KEY, ANTHROPIC_API_KEY (and AWS auth for Bedrock).")
    print(f"Runtime config file: {config.config_file}")
    return 0


def cmd_fzf_pick(args: argparse.Namespace) -> int:
    stdin_lines = _read_stdin_lines()
    candidates = _collect_candidates(args, stdin_lines)
    if not candidates:
        _stderr("No candidates found. Pipe input or use --from-cmd / --from-files.")
        return 2

    try:
        selections = run_fzf(
            candidates,
            multi=args.multi,
            query=args.query,
            preview=args.preview,
            header=args.header,
            prompt=args.prompt,
            binds=args.bind,
            extra_args=args.fzf_arg,
        )
    except FzfError as exc:
        _stderr(str(exc))
        return 2

    if args.remember_key:
        config = _get_config(args)
        for item in selections:
            append_history(config.history_file, args.remember_key, item)

    for item in selections:
        print(item)
    return 0


def cmd_fzf_history(args: argparse.Namespace) -> int:
    config = _get_config(args)
    rows = load_history(config.history_file, key=args.key, limit=args.limit)
    if not rows:
        _stderr("No history entries found.")
        return 1

    if args.pick:
        candidates = [entry.value for entry in rows]
        seen: set[str] = set()
        ordered = [x for x in candidates if not (x in seen or seen.add(x))]
        try:
            selections = run_fzf(
                ordered,
                multi=args.multi,
                query=args.query,
                header=args.header,
                prompt=args.prompt,
            )
        except FzfError as exc:
            _stderr(str(exc))
            return 2

        for item in selections:
            print(item)
        return 0

    for entry in rows:
        print(f"{entry.ts}\t{entry.key}\t{entry.value}")
    return 0


def cmd_ai_ask(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        provider = make_provider(config, args.provider)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    context = ""
    if args.input_file:
        if args.input_file == "-":
            context = _read_stdin_text()
        else:
            context = Path(args.input_file).read_text(encoding="utf-8")
    elif not sys.stdin.isatty():
        context = _read_stdin_text()

    prompt = args.prompt
    if context.strip():
        prompt = f"{args.prompt}\n\nContext:\n{context.strip()}"

    try:
        response = provider.ask(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
    except Exception as exc:  # noqa: BLE001
        _stderr(f"AI request failed: {exc}")
        return 2

    print(response.text)
    return 0


def _build_ai_pick_prompt(objective: str, candidates: list[str]) -> str:
    sample = candidates[: min(len(candidates), 150)]
    body = "\n".join(sample)
    return (
        "You are helping build a better fzf query. "
        "Given a user objective and candidate list, return strict JSON with keys "
        '"suggested_query" (string), "top_candidates" (array of strings), and "reasoning" (string). '
        "Do not include markdown.\n\n"
        f"Objective:\n{objective}\n\n"
        f"Candidates:\n{body}"
    )


def cmd_ai_pick(args: argparse.Namespace) -> int:
    stdin_lines = _read_stdin_lines()
    candidates = _collect_candidates(args, stdin_lines)
    if not candidates:
        _stderr("No candidates found. Pipe input or use --from-cmd / --from-files.")
        return 2

    config = _get_config(args)
    try:
        provider = make_provider(config, args.provider)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    suggested_query = args.query
    ai_reasoning = ""

    prompt = _build_ai_pick_prompt(args.objective, candidates)
    try:
        response = provider.ask(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
        parsed = _safe_extract_json(response.text)
        if parsed:
            maybe_query = parsed.get("suggested_query")
            if isinstance(maybe_query, str) and maybe_query.strip() and not suggested_query:
                suggested_query = maybe_query.strip()
            reasoning = parsed.get("reasoning")
            if isinstance(reasoning, str):
                ai_reasoning = reasoning.strip()
            top = parsed.get("top_candidates")
            if isinstance(top, list):
                hinted: list[str] = [x for x in top if isinstance(x, str) and x in candidates]
                seen: set[str] = set()
                prioritized = [x for x in hinted if not (x in seen or seen.add(x))]
                tail = [x for x in candidates if not (x in seen or seen.add(x))]
                candidates = prioritized + tail
    except Exception as exc:  # noqa: BLE001
        _stderr(f"AI hint failed, continuing without hints: {exc}")

    if args.show_ai and ai_reasoning:
        _stderr(f"AI reasoning: {ai_reasoning}")

    header = args.header
    if args.objective:
        prefix = f"Objective: {args.objective}"
        header = f"{prefix} | {header}" if header else prefix

    try:
        selections = run_fzf(
            candidates,
            multi=args.multi,
            query=suggested_query,
            preview=args.preview,
            header=header,
            prompt=args.prompt,
            binds=args.bind,
            extra_args=args.fzf_arg,
        )
    except FzfError as exc:
        _stderr(str(exc))
        return 2

    if args.remember_key:
        for item in selections:
            append_history(config.history_file, args.remember_key, item)

    for item in selections:
        print(item)
    return 0


def cmd_tools_list(args: argparse.Namespace) -> int:
    del args
    for name, description in list_tools():
        print(f"{name}\t{description}")
    return 0


def cmd_tools_run(args: argparse.Namespace) -> int:
    stdin_text = _read_stdin_text()
    try:
        output = run_tool(args.tool_name, args.tool_args, stdin_text)
    except Exception as exc:  # noqa: BLE001
        _stderr(f"tool failed: {exc}")
        return 2
    print(output)
    return 0


def cmd_agents_list(args: argparse.Namespace) -> int:
    del args
    for spec in list_agents():
        print(f"{spec.name}\t{spec.description}")
    return 0


def cmd_agents_run(args: argparse.Namespace) -> int:
    context = ""
    if args.input_file:
        if args.input_file == "-":
            context = _read_stdin_text()
        else:
            context = Path(args.input_file).read_text(encoding="utf-8")
    elif not sys.stdin.isatty():
        context = _read_stdin_text()

    try:
        prompt = build_agent_prompt(args.agent_name, args.goal, context)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    if args.show_prompt:
        _stderr(prompt)

    config = _get_config(args)
    try:
        provider = make_provider(config, args.provider)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    try:
        response = provider.ask(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
    except Exception as exc:  # noqa: BLE001
        _stderr(f"agent execution failed: {exc}")
        return 2

    print(response.text)
    return 0


def cmd_skills_list(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    specs = list_skills(
        config.skills_dir,
        include_builtin=not args.custom_only,
        additional_dirs=config.extra_skills_dirs,
    )

    if not args.no_plugins:
        for plugin_skill in list_plugin_skills(plugins):
            specs.append(
                SkillSpec(
                    name=plugin_skill.name,
                    description=plugin_skill.description,
                    instructions=plugin_skill.instructions,
                    tags=plugin_skill.tags,
                    source=f"plugin:{plugin_skill.plugin_name}",
                    path=None,
                )
            )

    filtered = specs
    if args.builtin_only:
        filtered = [spec for spec in specs if spec.source == "builtin"]
    if args.custom_only:
        filtered = [spec for spec in specs if spec.source == "file"]
    if args.plugin_only:
        filtered = [spec for spec in specs if spec.source.startswith("plugin:")]

    if not filtered:
        source_dirs = ", ".join(str(path) for path in (*config.extra_skills_dirs, config.skills_dir))
        _stderr(
            "No skills found. Create one with: omni skills scaffold <name> "
            f"(write dir: {config.skills_dir}, searched: {source_dirs})"
        )
        return 1

    for spec in filtered:
        tags = ",".join(spec.tags) if spec.tags else "-"
        print(f"{spec.name}\t{spec.source}\t{tags}\t{spec.description}")
    return 0


def cmd_skills_show(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    try:
        spec = _resolve_skill(config, plugins, args.skill_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    payload = {
        "name": spec.name,
        "description": spec.description,
        "tags": list(spec.tags),
        "source": spec.source,
        "path": str(spec.path) if spec.path else None,
        "command": spec.command,
        "command_timeout_seconds": spec.command_timeout_seconds,
        "instructions": spec.instructions,
    }

    if args.as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=True))
        return 0

    print(f"name: {payload['name']}")
    print(f"description: {payload['description']}")
    print(f"source: {payload['source']}")
    print(f"tags: {', '.join(payload['tags']) if payload['tags'] else '-'}")
    print(f"path: {payload['path'] or '-'}")
    print(f"command: {payload['command'] or '-'}")
    print(f"command_timeout_seconds: {payload['command_timeout_seconds'] or '-'}")
    print("instructions:")
    print(payload["instructions"])
    return 0


def cmd_skills_scaffold(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        if args.executable:
            path, script_path = scaffold_skill_with_options(
                config.skills_dir,
                args.skill_name,
                description=args.description or "",
                executable=True,
                command=args.command,
                command_timeout_seconds=args.command_timeout_seconds,
                executable_shell=args.executable_shell,
            )
        else:
            path = scaffold_skill(config.skills_dir, args.skill_name, args.description or "")
            script_path = None
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    print(path)
    if script_path is not None:
        print(script_path)
    return 0


def _load_skill_context(args: argparse.Namespace) -> str:
    inline_context = getattr(args, "context", None)
    if isinstance(inline_context, str) and inline_context.strip():
        return inline_context

    if args.input_file:
        if args.input_file == "-":
            return _read_stdin_text()
        return Path(args.input_file).read_text(encoding="utf-8")

    if not sys.stdin.isatty():
        return _read_stdin_text()
    return ""


def cmd_skills_run(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    try:
        spec = _resolve_skill(config, plugins, args.skill_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    context = _load_skill_context(args)

    engine = args.engine
    output_text = ""
    used_engine = engine

    if engine in {"auto", "code"} and spec.command:
        used_engine = "code"
        try:
            result = execute_skill_command(
                spec,
                args.goal,
                context,
                timeout_seconds=args.command_timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            _stderr(f"skill command execution failed: {exc}")
            return 2
        if result.returncode != 0:
            detail = result.stderr or result.stdout or "skill command failed"
            _stderr(f"skill command failed ({result.returncode}): {detail}")
            return 2
        output_text = result.stdout
    elif engine == "code":
        _stderr(f"skill '{spec.name}' has no executable command metadata")
        return 2
    else:
        used_engine = "ai"
        prompt = build_skill_prompt(spec, args.goal, context)
        if args.show_prompt:
            _stderr(prompt)

        try:
            provider = make_provider(config, args.provider)
        except ValueError as exc:
            _stderr(str(exc))
            return 2

        try:
            response = provider.ask(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
        except Exception as exc:  # noqa: BLE001
            _stderr(f"skill execution failed: {exc}")
            return 2
        output_text = response.text

    if args.remember_key:
        append_history(
            config.history_file,
            args.remember_key,
            f"skill={spec.name} engine={used_engine} goal={args.goal}",
        )

    print(output_text)
    return 0


def cmd_skills_test(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    try:
        spec = _resolve_skill(config, plugins, args.skill_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    context = _load_skill_context(args)
    goal = args.goal
    engine = args.engine

    if engine in {"auto", "code"} and spec.command:
        try:
            result = execute_skill_command(
                spec,
                goal,
                context,
                timeout_seconds=args.command_timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001
            _stderr(f"skill test command failed: {exc}")
            return 2

        if args.as_json:
            payload = {
                "skill": spec.name,
                "engine": "code",
                "command": result.command,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }
            print(json.dumps(payload, indent=2, ensure_ascii=True))
        else:
            if args.show_command:
                _stderr(f"command: {result.command}")
            if result.stdout:
                print(result.stdout)

        if result.returncode != 0:
            detail = result.stderr or result.stdout or "skill command failed"
            _stderr(f"skill test failed ({result.returncode}): {detail}")
            return result.returncode if 0 < result.returncode < 256 else 1
        return 0

    if engine == "code":
        _stderr(f"skill '{spec.name}' has no executable command metadata")
        return 2

    prompt = build_skill_prompt(spec, goal, context)
    if args.show_prompt:
        _stderr(prompt)

    try:
        provider = make_provider(config, args.provider)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    try:
        response = provider.ask(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
    except Exception as exc:  # noqa: BLE001
        _stderr(f"skill AI test failed: {exc}")
        return 2

    if args.as_json:
        payload = {
            "skill": spec.name,
            "engine": "ai",
            "output": response.text,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print(response.text)
    return 0


def cmd_hooks_list(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    hooks = load_hooks(config.hooks_file)
    if not args.file_only:
        plugin_hooks = load_hooks_from_items([item.raw_hook for item in list_plugin_hooks(plugins)])
        hooks.extend(plugin_hooks)

    if not hooks:
        _stderr(f"No hooks found. Create one with: omni hooks scaffold (file: {config.hooks_file})")
        return 1

    if args.as_json:
        payload = [
            {
                "name": hook.name,
                "event": hook.event,
                "phase": hook.phase,
                "enabled": hook.enabled,
                "stop_on_error": hook.stop_on_error,
                "timeout_seconds": hook.timeout_seconds,
                "command": hook.command,
            }
            for hook in hooks
        ]
        print(json.dumps(payload, indent=2, ensure_ascii=True))
        return 0

    for hook in hooks:
        state = "enabled" if hook.enabled else "disabled"
        print(
            f"{hook.name}\t{state}\t{hook.event}\t{hook.phase}\t"
            f"stop_on_error={hook.stop_on_error}\ttimeout={hook.timeout_seconds}\t{hook.command}"
        )
    return 0


def cmd_hooks_scaffold(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        path = scaffold_hooks_file(config.hooks_file)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    print(path)
    return 0


def cmd_hooks_run(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    hooks = load_hooks(config.hooks_file)
    if not args.file_only:
        hooks.extend(load_hooks_from_items([item.raw_hook for item in list_plugin_hooks(plugins)]))

    if not hooks:
        _stderr(f"No hooks found in {config.hooks_file}")
        return 1

    context: dict | None = None
    if args.context_json:
        try:
            decoded = json.loads(args.context_json)
            if not isinstance(decoded, dict):
                raise ValueError("--context-json must decode to an object")
            context = decoded
        except Exception as exc:  # noqa: BLE001
            _stderr(f"invalid --context-json: {exc}")
            return 2

    phases = [args.phase] if args.phase in {"pre", "post"} else ["pre", "post"]

    collected = []
    try:
        for phase in phases:
            collected.extend(
                run_hooks(
                    hooks,
                    event=args.event,
                    phase=phase,
                    context=context,
                    status=args.status,
                )
            )
    except HookExecutionError as exc:
        _stderr(str(exc))
        return 2

    if not collected:
        _stderr("No matching hooks were executed.")
        return 1

    for result in collected:
        print(f"{result.phase}\t{result.name}\t{result.returncode}\t{result.command}")
        if args.show_output:
            if result.stdout:
                _stderr(f"[{result.name}] stdout: {result.stdout}")
            if result.stderr:
                _stderr(f"[{result.name}] stderr: {result.stderr}")
    return 0


def cmd_mcp_servers(args: argparse.Namespace) -> int:
    config = _get_config(args)
    servers = load_mcp_servers(config.mcp_servers_file)
    if not servers:
        _stderr(f"No MCP servers configured in {config.mcp_servers_file}")
        return 1

    for name, command in sorted(servers.items()):
        print(f"{name}\t{command}")
    return 0


def cmd_mcp_ping(args: argparse.Namespace) -> int:
    config = _get_config(args)
    servers = load_mcp_servers(config.mcp_servers_file)
    try:
        server_cmd = _resolve_mcp_server(args.server, config.default_mcp_server, servers)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    try:
        with MCPStdioClient(server_cmd) as client:
            init = client.initialize()
            try:
                ping = client.ping()
            except MCPError:
                ping = {}
    except MCPError as exc:
        _stderr(str(exc))
        return 2

    print(json.dumps({"initialize": init, "ping": ping}, indent=2, ensure_ascii=True))
    return 0


def cmd_mcp_tools(args: argparse.Namespace) -> int:
    config = _get_config(args)
    servers = load_mcp_servers(config.mcp_servers_file)
    try:
        server_cmd = _resolve_mcp_server(args.server, config.default_mcp_server, servers)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    try:
        with MCPStdioClient(server_cmd) as client:
            client.initialize()
            result = client.list_tools()
    except MCPError as exc:
        _stderr(str(exc))
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


def cmd_mcp_call(args: argparse.Namespace) -> int:
    config = _get_config(args)
    servers = load_mcp_servers(config.mcp_servers_file)
    try:
        server_cmd = _resolve_mcp_server(args.server, config.default_mcp_server, servers)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    try:
        tool_args = json.loads(args.args_json)
        if not isinstance(tool_args, dict):
            raise ValueError("--args-json must decode to an object")
    except Exception as exc:  # noqa: BLE001
        _stderr(f"invalid --args-json: {exc}")
        return 2

    try:
        with MCPStdioClient(server_cmd) as client:
            client.initialize()
            result = client.call_tool(args.tool_name, tool_args)
    except MCPError as exc:
        _stderr(str(exc))
        return 2

    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


def cmd_plugins_list(args: argparse.Namespace) -> int:
    plugins = _get_plugins(args)
    if not plugins:
        _stderr("No plugins found. Add JSON plugin manifests under ~/.omni/plugins or install entrypoint plugins.")
        return 1

    for plugin in plugins:
        print(
            f"{plugin.name}\tv{plugin.version}\t"
            f"commands={len(plugin.commands)}\tskills={len(plugin.skills)}\t"
            f"contexts={len(plugin.context_providers)}\thooks={len(plugin.hooks)}\t{plugin.source}"
        )
    return 0


def cmd_plugins_commands(args: argparse.Namespace) -> int:
    commands = list_plugin_commands(_get_plugins(args))
    if not commands:
        _stderr("No plugin commands found.")
        return 1
    for command in commands:
        print(f"{command.name}\t{command.plugin_name}\t{command.description}")
    return 0


def cmd_plugins_skills(args: argparse.Namespace) -> int:
    skills = list_plugin_skills(_get_plugins(args))
    if not skills:
        _stderr("No plugin skills found.")
        return 1
    for skill in skills:
        tags = ",".join(skill.tags) if skill.tags else "-"
        print(f"{skill.name}\t{skill.plugin_name}\t{tags}\t{skill.description}")
    return 0


def cmd_plugins_run(args: argparse.Namespace) -> int:
    plugins = _get_plugins(args)
    stdin_text = _read_stdin_text()
    try:
        command = find_plugin_command(plugins, args.command_name)
        output = run_plugin_command(command, args.command_args, stdin_text)
    except Exception as exc:  # noqa: BLE001
        _stderr(f"plugin command failed: {exc}")
        return 2

    if output:
        print(output)
    return 0


def cmd_context_list(args: argparse.Namespace) -> int:
    providers = list_context_providers(_get_plugins(args))
    for provider in providers:
        print(f"{provider.name}\t{provider.source}\t{provider.description}")
    return 0


def cmd_context_collect(args: argparse.Namespace) -> int:
    stdin_text = _read_stdin_text()
    try:
        value = collect_context(
            args.provider_name,
            args=args.provider_args,
            stdin_text=stdin_text,
            plugins=_get_plugins(args),
        )
    except Exception as exc:  # noqa: BLE001
        _stderr(f"context provider failed: {exc}")
        return 2

    if args.remember_key:
        config = _get_config(args)
        append_history(config.history_file, args.remember_key, value)

    print(value)
    return 0


def cmd_profiles_list(args: argparse.Namespace) -> int:
    config = _get_config(args)
    profiles = load_profiles(config.profiles_dir)
    if not profiles:
        _stderr(f"No profiles found in {config.profiles_dir}")
        return 1
    for profile in profiles:
        print(f"{profile.name}\t{profile.description}\t{profile.source}")
    return 0


def cmd_profiles_show(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        profile = get_profile(config.profiles_dir, args.profile_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    payload = {
        "name": profile.name,
        "description": profile.description,
        "source": str(profile.source),
        "overrides": profile.overrides,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    return 0


def cmd_profiles_scaffold(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        path = scaffold_profile(config.profiles_dir, args.profile_name, args.description or "")
    except ValueError as exc:
        _stderr(str(exc))
        return 2
    print(path)
    return 0


def cmd_guardrails_list(args: argparse.Namespace) -> int:
    config = _get_config(args)
    rules = load_guardrails(config.guardrails_file)
    if not rules:
        _stderr(f"No guardrails rules found in {config.guardrails_file}")
        return 1

    for rule in rules:
        print(
            f"{rule.name}\t{rule.event}\t{rule.action}\t"
            f"enabled={rule.enabled}\tmode={rule.mode}\tconditions={len(rule.conditions)}"
        )
    return 0


def cmd_guardrails_scaffold(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        path = scaffold_guardrails_file(config.guardrails_file)
    except ValueError as exc:
        _stderr(str(exc))
        return 2
    print(path)
    return 0


def cmd_guardrails_check(args: argparse.Namespace) -> int:
    config = _get_config(args)
    rules = load_guardrails(config.guardrails_file)
    if not rules:
        _stderr(f"No guardrails rules found in {config.guardrails_file}")
        return 1

    context = {}
    if args.context_json:
        try:
            decoded = json.loads(args.context_json)
            if isinstance(decoded, dict):
                context = decoded
            else:
                raise ValueError("--context-json must decode to an object")
        except Exception as exc:  # noqa: BLE001
            _stderr(f"invalid --context-json: {exc}")
            return 2

    decision = evaluate_guardrails(rules, event=args.event, context=context)
    for warning in decision.warnings:
        _stderr(f"guardrail warning: {warning}")

    if not decision.allowed:
        for violation in decision.denied_by:
            _stderr(f"guardrail deny: {violation}")
        return 2

    print("allowed")
    return 0


def cmd_flow_list(args: argparse.Namespace) -> int:
    config = _get_config(args)
    flows = load_flows(config.flows_dir)
    if not flows:
        _stderr(f"No flows found in {config.flows_dir}")
        return 1
    for flow in flows:
        print(f"{flow.name}\tsteps={len(flow.steps)}\t{flow.description}\t{flow.source}")
    return 0


def cmd_flow_show(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        flow = get_flow(config.flows_dir, args.flow_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    payload = {
        "name": flow.name,
        "description": flow.description,
        "source": str(flow.source),
        "steps": [
            {
                "name": step.name,
                "kind": step.kind,
                "action": step.action,
                "args": step.args,
            }
            for step in flow.steps
        ],
    }
    print(json.dumps(payload, indent=2, ensure_ascii=True))
    return 0


def cmd_flow_scaffold(args: argparse.Namespace) -> int:
    config = _get_config(args)
    try:
        path = scaffold_flow(config.flows_dir, args.flow_name, args.description or "")
    except ValueError as exc:
        _stderr(str(exc))
        return 2
    print(path)
    return 0


def cmd_flow_run(args: argparse.Namespace) -> int:
    config = _get_config(args)
    plugins = _get_plugins(args)
    try:
        flow = get_flow(config.flows_dir, args.flow_name)
    except ValueError as exc:
        _stderr(str(exc))
        return 2

    state: dict[str, str] = {
        "flow": flow.name,
        "goal": args.goal or "",
        "last_output": "",
        "last_context": "",
    }

    if args.input_file:
        state["last_context"] = Path(args.input_file).read_text(encoding="utf-8")
        state["last_output"] = state["last_context"]

    for index, step in enumerate(flow.steps, start=1):
        rendered_args = render_templates(step.args, state)
        if not isinstance(rendered_args, dict):
            rendered_args = {}

        try:
            kind = step.kind.lower()
            if kind == "context":
                provider_args: list[str] = []
                raw_args = rendered_args.get("args")
                if isinstance(raw_args, list):
                    provider_args = [str(item) for item in raw_args]
                elif "path" in rendered_args:
                    provider_args = [str(rendered_args["path"])]
                elif "var" in rendered_args:
                    provider_args = [str(rendered_args["var"])]
                elif "command" in rendered_args:
                    provider_args = [str(rendered_args["command"])]

                value = collect_context(
                    step.action,
                    args=provider_args,
                    stdin_text=state.get("last_output", ""),
                    plugins=plugins,
                )
                state["last_context"] = value
                state["last_output"] = value

            elif kind == "ai":
                provider_name = str(rendered_args.get("provider") or args.provider or config.default_provider)
                prompt = str(rendered_args.get("prompt") or step.action).strip()
                context = str(rendered_args.get("context") or state.get("last_context", "")).strip()
                if context:
                    prompt = f"{prompt}\n\nContext:\n{context}"

                max_tokens = int(rendered_args.get("max_tokens") or args.max_tokens)
                temperature = float(rendered_args.get("temperature") or args.temperature)
                response = make_provider(config, provider_name).ask(
                    prompt,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                state["last_output"] = response.text

            elif kind == "skill":
                skill = _resolve_skill(config, plugins, step.action)
                goal = str(rendered_args.get("goal") or args.goal or f"Execute skill {skill.name}")
                context = str(rendered_args.get("context") or state.get("last_context") or state.get("last_output"))
                engine = str(rendered_args.get("engine") or "auto").strip().lower()
                if engine not in {"auto", "ai", "code"}:
                    engine = "auto"

                if engine in {"auto", "code"} and skill.command:
                    timeout_override = rendered_args.get("command_timeout_seconds")
                    timeout_seconds: int | None = None
                    if timeout_override is not None:
                        try:
                            parsed_timeout = int(timeout_override)
                        except (TypeError, ValueError):
                            parsed_timeout = 0
                        if parsed_timeout > 0:
                            timeout_seconds = parsed_timeout
                    result = execute_skill_command(skill, goal, context, timeout_seconds=timeout_seconds)
                    if result.returncode != 0:
                        detail = result.stderr or result.stdout or "skill command failed"
                        raise RuntimeError(detail)
                    state["last_output"] = result.stdout
                elif engine == "code":
                    raise RuntimeError(f"skill '{skill.name}' has no executable command metadata")
                else:
                    provider_name = str(rendered_args.get("provider") or args.provider or config.default_provider)
                    max_tokens = int(rendered_args.get("max_tokens") or args.max_tokens)
                    temperature = float(rendered_args.get("temperature") or args.temperature)
                    prompt = build_skill_prompt(skill, goal, context)
                    response = make_provider(config, provider_name).ask(
                        prompt,
                        max_tokens=max_tokens,
                        temperature=temperature,
                    )
                    state["last_output"] = response.text

            elif kind == "tool":
                tool_args = rendered_args.get("args")
                if not isinstance(tool_args, list):
                    tool_args = []
                stdin_text = str(rendered_args.get("input") or state.get("last_output", ""))
                state["last_output"] = run_tool(step.action, [str(item) for item in tool_args], stdin_text)

            elif kind == "mcp":
                servers = load_mcp_servers(config.mcp_servers_file)
                server_raw = rendered_args.get("server")
                server_name = str(server_raw) if isinstance(server_raw, str) else args.server
                server_cmd = _resolve_mcp_server(server_name, config.default_mcp_server, servers)
                tool_name = str(rendered_args.get("tool_name") or step.action)
                tool_args = rendered_args.get("args")
                if not isinstance(tool_args, dict):
                    tool_args = {}
                with MCPStdioClient(server_cmd) as client:
                    client.initialize()
                    result = client.call_tool(tool_name, tool_args)
                state["last_output"] = json.dumps(result, ensure_ascii=True)

            elif kind == "plugin-command":
                cmd = find_plugin_command(plugins, step.action)
                raw_args = rendered_args.get("args")
                command_args = [str(item) for item in raw_args] if isinstance(raw_args, list) else []
                state["last_output"] = run_plugin_command(cmd, command_args, state.get("last_output", ""))

            elif kind == "command":
                shell_command = str(rendered_args.get("command") or step.action)
                stdin_text = str(rendered_args.get("input") or state.get("last_output", ""))
                proc = subprocess.run(
                    shell_command,
                    shell=True,
                    check=False,
                    capture_output=True,
                    text=True,
                    input=stdin_text,
                )
                if proc.returncode != 0:
                    detail = (proc.stderr or proc.stdout or "command step failed").strip()
                    raise RuntimeError(detail)
                state["last_output"] = (proc.stdout or "").strip()

            else:
                raise ValueError(f"unsupported flow step kind: {step.kind}")

            if args.verbose:
                _stderr(f"flow step {index}/{len(flow.steps)} '{step.name}' completed")

        except Exception as exc:  # noqa: BLE001
            _stderr(f"flow step '{step.name}' failed: {exc}")
            return 2

    if args.as_json:
        print(json.dumps(state, indent=2, ensure_ascii=True))
    else:
        print(state.get("last_output", ""))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omni",
        description=(
            "omni is a Swissknife CLI for fuzzy workflows, AI assistants, reusable skills, "
            "plugins, flows, guardrails, hooks automation, and MCP server access."
        ),
    )
    profile_arg = parser.add_argument("--profile", help="Optional runtime profile name from ~/.omni/profiles.")
    profile_arg.completer = _profile_name_completer
    parser.add_argument("--no-hooks", action="store_true", help="Disable automatic pre/post hooks.")
    parser.add_argument("--no-guardrails", action="store_true", help="Disable automatic guardrails checks.")
    sub = parser.add_subparsers(dest="group", required=True)

    init_group = sub.add_parser("init", help="Create and bootstrap ~/.omni defaults (config, files, directories).")
    init_group.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite default JSON files (config, mcp_servers, hooks, guardrails).",
    )
    init_group.add_argument("--as-json", action="store_true", help="Render bootstrap results as JSON.")
    init_group.set_defaults(func=cmd_init)

    completion_group = sub.add_parser("completion", help="Generate shell completion registration code.")
    completion_group.add_argument(
        "--shell",
        choices=COMPLETION_SHELL_CHOICES,
        default="bash",
        help="Shell type for generated completion script.",
    )
    completion_group.add_argument(
        "--no-defaults",
        action="store_true",
        help="Disable fallback to shell default completion when no matches are found.",
    )
    completion_group.set_defaults(func=cmd_completion)

    fzf_group = sub.add_parser("fzf", help="fzf-oriented workflows with history and AI-ready hooks.")
    fzf_sub = fzf_group.add_subparsers(dest="fzf_command", required=True)

    pick = fzf_sub.add_parser("pick", help="Run fzf over candidates from stdin or a source option.")
    pick.add_argument("--from-cmd", help="Shell command to generate candidate lines.")
    pick.add_argument("--from-files", action="store_true", help="Use project file list as candidates.")
    pick.add_argument("--multi", action="store_true", help="Enable multi-select mode.")
    pick.add_argument("--query", help="Initial fzf query.")
    pick.add_argument("--preview", help="fzf --preview command.")
    pick.add_argument("--header", help="fzf header text.")
    pick.add_argument("--prompt", default="omni> ", help="fzf prompt label.")
    pick.add_argument("--bind", action="append", default=[], help="Repeatable fzf --bind entries.")
    pick.add_argument("--fzf-arg", action="append", default=[], help="Repeatable raw extra arg for fzf.")
    pick.add_argument("--remember-key", help="Store selected values under this history key.")
    pick.set_defaults(func=cmd_fzf_pick)

    history = fzf_sub.add_parser("history", help="Inspect or pick from previous selections.")
    history.add_argument("--key", help="Filter history by key.")
    history.add_argument("--limit", type=int, default=200, help="Max history entries to read.")
    history.add_argument("--pick", action="store_true", help="Run fzf over history values.")
    history.add_argument("--multi", action="store_true", help="Enable multi-select when using --pick.")
    history.add_argument("--query", help="Initial query when using --pick.")
    history.add_argument("--header", help="Header when using --pick.")
    history.add_argument("--prompt", default="history> ", help="Prompt when using --pick.")
    history.set_defaults(func=cmd_fzf_history)

    ai_group = sub.add_parser("ai", help="AI workflows for direct prompts and AI-assisted fzf selection.")
    ai_sub = ai_group.add_subparsers(dest="ai_command", required=True)

    ai_ask = ai_sub.add_parser("ask", help="Send a direct prompt to Gemini, Claude, or Bedrock.")
    ai_ask.add_argument("prompt", help="Prompt text for the provider.")
    ai_ask.add_argument("--provider", choices=PROVIDER_CHOICES, help="AI provider override.")
    ai_ask.add_argument("--input-file", help="Optional context file path or '-' for stdin.")
    ai_ask.add_argument("--max-tokens", type=int, default=800, help="Response token budget.")
    ai_ask.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature.")
    ai_ask.set_defaults(func=cmd_ai_ask)

    ai_pick = ai_sub.add_parser("pick", help="Use AI to suggest a query and ranking, then run fzf.")
    ai_pick.add_argument("objective", help="Goal used to guide AI ranking and query suggestion.")
    ai_pick.add_argument("--provider", choices=PROVIDER_CHOICES, help="AI provider override.")
    ai_pick.add_argument("--from-cmd", help="Shell command to generate candidate lines.")
    ai_pick.add_argument("--from-files", action="store_true", help="Use project file list as candidates.")
    ai_pick.add_argument("--multi", action="store_true", help="Enable multi-select mode.")
    ai_pick.add_argument("--query", help="Manual initial query, overrides AI query if set.")
    ai_pick.add_argument("--preview", help="fzf --preview command.")
    ai_pick.add_argument("--header", help="fzf header text.")
    ai_pick.add_argument("--prompt", default="ai> ", help="fzf prompt label.")
    ai_pick.add_argument("--bind", action="append", default=[], help="Repeatable fzf --bind entries.")
    ai_pick.add_argument("--fzf-arg", action="append", default=[], help="Repeatable raw extra arg for fzf.")
    ai_pick.add_argument("--remember-key", help="Store selected values under this history key.")
    ai_pick.add_argument("--show-ai", action="store_true", help="Print AI reasoning to stderr.")
    ai_pick.add_argument("--max-tokens", type=int, default=700, help="AI response token budget.")
    ai_pick.add_argument("--temperature", type=float, default=0.2, help="AI sampling temperature.")
    ai_pick.set_defaults(func=cmd_ai_pick)

    tools_group = sub.add_parser("tools", help="Built-in utility tools.")
    tools_sub = tools_group.add_subparsers(dest="tools_command", required=True)

    tools_list = tools_sub.add_parser("list", help="List available built-in tools.")
    tools_list.set_defaults(func=cmd_tools_list)

    tools_run = tools_sub.add_parser("run", help="Run a built-in tool.")
    tools_run_name = tools_run.add_argument("tool_name", help="Tool name. See `omni tools list`.")
    tools_run_name.completer = _tool_name_completer
    tools_run.add_argument("tool_args", nargs=argparse.REMAINDER, help="Arguments forwarded to the tool.")
    tools_run.set_defaults(func=cmd_tools_run)

    agents_group = sub.add_parser("agents", help="Task-oriented AI agents.")
    agents_sub = agents_group.add_subparsers(dest="agents_command", required=True)

    agents_list = agents_sub.add_parser("list", help="List available agent profiles.")
    agents_list.set_defaults(func=cmd_agents_list)

    agents_run = agents_sub.add_parser("run", help="Run a named agent profile using an AI provider.")
    agents_run_name = agents_run.add_argument("agent_name", help="Agent name. See `omni agents list`.")
    agents_run_name.completer = _agent_name_completer
    agents_run.add_argument("goal", help="Goal or request for the agent.")
    agents_run.add_argument("--provider", choices=PROVIDER_CHOICES, help="AI provider override.")
    agents_run.add_argument("--input-file", help="Optional context file path or '-' for stdin.")
    agents_run.add_argument("--show-prompt", action="store_true", help="Print composed prompt to stderr.")
    agents_run.add_argument("--max-tokens", type=int, default=800, help="Response token budget.")
    agents_run.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature.")
    agents_run.set_defaults(func=cmd_agents_run)

    skills_group = sub.add_parser("skills", help="Reusable skill definitions for specialized AI workflows.")
    skills_sub = skills_group.add_subparsers(dest="skills_command", required=True)

    skills_list = skills_sub.add_parser("list", help="List available built-in, custom, and plugin skills.")
    skills_list_filter = skills_list.add_mutually_exclusive_group()
    skills_list_filter.add_argument("--builtin-only", action="store_true", help="Show only built-in skills.")
    skills_list_filter.add_argument("--custom-only", action="store_true", help="Show only custom file-based skills.")
    skills_list_filter.add_argument("--plugin-only", action="store_true", help="Show only plugin-provided skills.")
    skills_list.add_argument("--no-plugins", action="store_true", help="Exclude plugin-provided skills.")
    skills_list.set_defaults(func=cmd_skills_list)

    skills_show = skills_sub.add_parser("show", help="Show details and instructions for a skill.")
    skills_show_name = skills_show.add_argument("skill_name", help="Skill name to inspect.")
    skills_show_name.completer = _skill_name_completer
    skills_show.add_argument("--as-json", action="store_true", help="Render skill details as JSON.")
    skills_show.set_defaults(func=cmd_skills_show)

    skills_scaffold = skills_sub.add_parser("scaffold", help="Create a starter custom skill file.")
    skills_scaffold.add_argument("skill_name", help="Name for the new skill.")
    skills_scaffold.add_argument("--description", help="Optional skill description.")
    skills_scaffold.add_argument(
        "--executable",
        action="store_true",
        help="Scaffold a command-backed executable skill and starter script.",
    )
    skills_scaffold.add_argument(
        "--command",
        help="Optional command override for executable scaffolds.",
    )
    skills_scaffold.add_argument(
        "--command-timeout-seconds",
        type=int,
        default=60,
        help="Timeout value written to command_timeout_seconds for executable scaffolds.",
    )
    skills_scaffold.add_argument(
        "--executable-shell",
        choices=["python", "bash"],
        default="python",
        help="Starter script type when using --executable.",
    )
    skills_scaffold.set_defaults(func=cmd_skills_scaffold)

    skills_run = skills_sub.add_parser("run", help="Run a skill using an AI provider.")
    skills_run_name = skills_run.add_argument("skill_name", help="Skill name to execute.")
    skills_run_name.completer = _skill_name_completer
    skills_run.add_argument("goal", help="Goal or request for the skill.")
    skills_run.add_argument("--provider", choices=PROVIDER_CHOICES, help="AI provider override.")
    skills_run.add_argument("--input-file", help="Optional context file path or '-' for stdin.")
    skills_run.add_argument("--show-prompt", action="store_true", help="Print composed prompt to stderr.")
    skills_run.add_argument(
        "--engine",
        choices=["auto", "ai", "code"],
        default="auto",
        help="Skill runtime engine: auto uses code when command is defined, else AI.",
    )
    skills_run.add_argument(
        "--command-timeout-seconds",
        type=int,
        help="Override timeout for executable skill commands.",
    )
    skills_run.add_argument("--max-tokens", type=int, default=800, help="Response token budget.")
    skills_run.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature.")
    skills_run.add_argument("--remember-key", help="Store a skill run marker in history.")
    skills_run.set_defaults(func=cmd_skills_run)

    skills_test = skills_sub.add_parser("test", help="Smoke-test a skill runtime (code or AI).")
    skills_test_name = skills_test.add_argument("skill_name", help="Skill name to test.")
    skills_test_name.completer = _skill_name_completer
    skills_test.add_argument(
        "--goal",
        default="Run a quick skill smoke test.",
        help="Goal passed into the skill test execution.",
    )
    skills_test.add_argument("--context", help="Inline context text for the skill test.")
    skills_test.add_argument("--input-file", help="Optional context file path or '-' for stdin.")
    skills_test.add_argument(
        "--engine",
        choices=["auto", "ai", "code"],
        default="code",
        help="Test engine. code requires command metadata; auto falls back to AI.",
    )
    skills_test.add_argument(
        "--command-timeout-seconds",
        type=int,
        help="Override timeout for executable skill commands.",
    )
    skills_test.add_argument("--provider", choices=PROVIDER_CHOICES, help="AI provider override for AI-mode tests.")
    skills_test.add_argument("--max-tokens", type=int, default=400, help="AI response token budget for AI-mode tests.")
    skills_test.add_argument("--temperature", type=float, default=0.1, help="AI sampling temperature for AI-mode tests.")
    skills_test.add_argument("--show-command", action="store_true", help="Print executable command to stderr in code-mode tests.")
    skills_test.add_argument("--show-prompt", action="store_true", help="Print composed prompt to stderr in AI-mode tests.")
    skills_test.add_argument("--as-json", action="store_true", help="Render test result as JSON.")
    skills_test.set_defaults(func=cmd_skills_test)

    hooks_group = sub.add_parser("hooks", help="Kiro-style hook automation for omni command events.")
    hooks_sub = hooks_group.add_subparsers(dest="hooks_command", required=True)

    hooks_list = hooks_sub.add_parser("list", help="List hooks loaded from the hooks file.")
    hooks_list.add_argument("--as-json", action="store_true", help="Render hooks as JSON.")
    hooks_list.add_argument("--file-only", action="store_true", help="Exclude plugin-provided hooks.")
    hooks_list.set_defaults(func=cmd_hooks_list)

    hooks_scaffold = hooks_sub.add_parser("scaffold", help="Create a starter hooks.json file.")
    hooks_scaffold.set_defaults(func=cmd_hooks_scaffold)

    hooks_run = hooks_sub.add_parser("run", help="Manually run matching hooks for an event.")
    hooks_run.add_argument("event", help="Event name, for example ai.ask or skills.run.")
    hooks_run.add_argument("--phase", choices=["pre", "post", "both"], default="both", help="Hook phase to execute.")
    hooks_run.add_argument("--status", type=int, default=0, help="Status value exposed as OMNI_HOOK_STATUS.")
    hooks_run.add_argument("--context-json", help="Optional JSON object passed to OMNI_HOOK_CONTEXT.")
    hooks_run.add_argument("--file-only", action="store_true", help="Exclude plugin-provided hooks.")
    hooks_run.add_argument("--show-output", action="store_true", help="Print hook stdout/stderr to stderr.")
    hooks_run.set_defaults(func=cmd_hooks_run)

    mcp_group = sub.add_parser("mcp", help="Access Model Context Protocol servers over stdio.")
    mcp_sub = mcp_group.add_subparsers(dest="mcp_command", required=True)

    mcp_servers = mcp_sub.add_parser("servers", help="List named MCP servers from config file.")
    mcp_servers.set_defaults(func=cmd_mcp_servers)

    mcp_ping = mcp_sub.add_parser("ping", help="Initialize and ping an MCP server.")
    mcp_ping_server = mcp_ping.add_argument("--server", help="Server command or configured server name.")
    mcp_ping_server.completer = _mcp_server_name_completer
    mcp_ping.set_defaults(func=cmd_mcp_ping)

    mcp_tools = mcp_sub.add_parser("tools", help="List tools exposed by an MCP server.")
    mcp_tools_server = mcp_tools.add_argument("--server", help="Server command or configured server name.")
    mcp_tools_server.completer = _mcp_server_name_completer
    mcp_tools.set_defaults(func=cmd_mcp_tools)

    mcp_call = mcp_sub.add_parser("call", help="Call an MCP tool by name with JSON args.")
    mcp_call.add_argument("tool_name", help="MCP tool name.")
    mcp_call.add_argument("--args-json", default="{}", help="JSON object passed as tool arguments.")
    mcp_call_server = mcp_call.add_argument("--server", help="Server command or configured server name.")
    mcp_call_server.completer = _mcp_server_name_completer
    mcp_call.set_defaults(func=cmd_mcp_call)

    plugins_group = sub.add_parser("plugins", help="Plugin SDK and registry commands.")
    plugins_sub = plugins_group.add_subparsers(dest="plugins_command", required=True)

    plugins_list = plugins_sub.add_parser("list", help="List discovered plugins.")
    plugins_list.set_defaults(func=cmd_plugins_list)

    plugins_commands = plugins_sub.add_parser("commands", help="List plugin commands.")
    plugins_commands.set_defaults(func=cmd_plugins_commands)

    plugins_skills = plugins_sub.add_parser("skills", help="List plugin-provided skills.")
    plugins_skills.set_defaults(func=cmd_plugins_skills)

    plugins_run = plugins_sub.add_parser("run", help="Run a plugin command.")
    plugins_run_name = plugins_run.add_argument("command_name", help="Plugin command name.")
    plugins_run_name.completer = _plugin_command_name_completer
    plugins_run.add_argument("command_args", nargs=argparse.REMAINDER, help="Arguments for the plugin command.")
    plugins_run.set_defaults(func=cmd_plugins_run)

    context_group = sub.add_parser("context", help="Context provider utilities.")
    context_sub = context_group.add_subparsers(dest="context_command", required=True)

    context_list = context_sub.add_parser("list", help="List available context providers.")
    context_list.set_defaults(func=cmd_context_list)

    context_collect = context_sub.add_parser("collect", help="Collect context from a provider.")
    context_collect_name = context_collect.add_argument(
        "provider_name", help="Provider name, for example git-diff or file."
    )
    context_collect_name.completer = _context_provider_name_completer
    context_collect.add_argument("provider_args", nargs=argparse.REMAINDER, help="Provider arguments.")
    context_collect.add_argument("--remember-key", help="Store collected context in history.")
    context_collect.set_defaults(func=cmd_context_collect)

    profiles_group = sub.add_parser("profiles", help="Team profile packs and runtime overrides.")
    profiles_sub = profiles_group.add_subparsers(dest="profiles_command", required=True)

    profiles_list = profiles_sub.add_parser("list", help="List profile definitions.")
    profiles_list.set_defaults(func=cmd_profiles_list)

    profiles_show = profiles_sub.add_parser("show", help="Show profile details.")
    profiles_show_name = profiles_show.add_argument("profile_name", help="Profile name.")
    profiles_show_name.completer = _profile_name_completer
    profiles_show.set_defaults(func=cmd_profiles_show)

    profiles_scaffold = profiles_sub.add_parser("scaffold", help="Create a starter profile.")
    profiles_scaffold.add_argument("profile_name", help="Profile name.")
    profiles_scaffold.add_argument("--description", help="Optional profile description.")
    profiles_scaffold.set_defaults(func=cmd_profiles_scaffold)

    guardrails_group = sub.add_parser("guardrails", help="Policy guardrails management.")
    guardrails_sub = guardrails_group.add_subparsers(dest="guardrails_command", required=True)

    guardrails_list = guardrails_sub.add_parser("list", help="List guardrail rules.")
    guardrails_list.set_defaults(func=cmd_guardrails_list)

    guardrails_scaffold = guardrails_sub.add_parser("scaffold", help="Create a starter guardrails file.")
    guardrails_scaffold.set_defaults(func=cmd_guardrails_scaffold)

    guardrails_check = guardrails_sub.add_parser("check", help="Evaluate guardrails for an event/context.")
    guardrails_check.add_argument("event", help="Event name, for example ai.ask.")
    guardrails_check.add_argument("--context-json", help="Context JSON object to evaluate.")
    guardrails_check.set_defaults(func=cmd_guardrails_check)

    flow_group = sub.add_parser("flow", help="Composable multi-step workflow pipelines.")
    flow_sub = flow_group.add_subparsers(dest="flow_command", required=True)

    flow_list = flow_sub.add_parser("list", help="List available flows.")
    flow_list.set_defaults(func=cmd_flow_list)

    flow_show = flow_sub.add_parser("show", help="Show flow definition.")
    flow_show_name = flow_show.add_argument("flow_name", help="Flow name.")
    flow_show_name.completer = _flow_name_completer
    flow_show.set_defaults(func=cmd_flow_show)

    flow_scaffold = flow_sub.add_parser("scaffold", help="Create a starter flow definition.")
    flow_scaffold.add_argument("flow_name", help="Flow name.")
    flow_scaffold.add_argument("--description", help="Optional flow description.")
    flow_scaffold.set_defaults(func=cmd_flow_scaffold)

    flow_run = flow_sub.add_parser("run", help="Execute a flow definition.")
    flow_run_name = flow_run.add_argument("flow_name", help="Flow name.")
    flow_run_name.completer = _flow_name_completer
    flow_run.add_argument("--goal", help="Optional high-level goal passed to flow steps.")
    flow_run.add_argument("--provider", choices=PROVIDER_CHOICES, help="Default AI provider override.")
    flow_run.add_argument("--server", help="Default MCP server override.")
    flow_run.add_argument("--input-file", help="Optional context file used as initial state.")
    flow_run.add_argument("--max-tokens", type=int, default=800, help="Default AI token budget for flow AI steps.")
    flow_run.add_argument("--temperature", type=float, default=0.2, help="Default AI temperature for flow AI steps.")
    flow_run.add_argument("--verbose", action="store_true", help="Print step-level progress to stderr.")
    flow_run.add_argument("--as-json", action="store_true", help="Return full flow state as JSON.")
    flow_run.set_defaults(func=cmd_flow_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argcomplete is not None and argv is None:
        argcomplete.autocomplete(parser)
    args = parser.parse_args(argv)

    base_config = load_config()
    selected_profile = getattr(args, "profile", None) or base_config.default_profile
    config = base_config
    if selected_profile:
        try:
            profile = get_profile(base_config.profiles_dir, selected_profile)
            config = apply_profile(base_config, profile)
        except ValueError as exc:
            _stderr(str(exc))
            return 2

    plugins = load_plugins(config.plugins_dir)
    setattr(args, "_config", config)
    setattr(args, "_plugins", plugins)

    event_name = _infer_event_name(args)

    run_automatic_guardrails = not bool(getattr(args, "no_guardrails", False)) and getattr(args, "group", None) != "guardrails"
    if run_automatic_guardrails:
        rules = load_guardrails(config.guardrails_file)
        if rules:
            context = _build_hook_context(args, event_name)
            decision = evaluate_guardrails(rules, event=event_name, context=context)
            for warning in decision.warnings:
                _stderr(f"guardrail warning: {warning}")
            if not decision.allowed:
                for violation in decision.denied_by:
                    _stderr(f"guardrail deny: {violation}")
                return 2

    hooks = []
    run_automatic_hooks = not bool(getattr(args, "no_hooks", False)) and getattr(args, "group", None) != "hooks"
    if run_automatic_hooks:
        hooks = load_hooks(config.hooks_file)
        plugin_hook_specs = list_plugin_hooks(plugins)
        if plugin_hook_specs:
            hooks.extend(load_hooks_from_items([item.raw_hook for item in plugin_hook_specs]))
        if hooks:
            context = _build_hook_context(args, event_name)
            try:
                pre_results = run_hooks(hooks, event=event_name, phase="pre", context=context, status=None)
                _report_hook_failures(pre_results)
            except HookExecutionError as exc:
                _stderr(str(exc))
                return 2

    status = args.func(args)

    if run_automatic_hooks and hooks:
        context = _build_hook_context(args, event_name)
        try:
            post_results = run_hooks(hooks, event=event_name, phase="post", context=context, status=status)
            _report_hook_failures(post_results)
        except HookExecutionError as exc:
            _stderr(str(exc))
            if status == 0:
                return 2

    return status
