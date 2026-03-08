from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os


@dataclass(frozen=True)
class AppConfig:
    config_file: Path
    data_dir: Path
    history_file: Path
    mcp_servers_file: Path
    skills_dir: Path
    extra_skills_dirs: tuple[Path, ...]
    hooks_file: Path
    plugins_dir: Path
    flows_dir: Path
    profiles_dir: Path
    guardrails_file: Path
    default_profile: str | None
    default_context_providers: tuple[str, ...]
    default_provider: str
    gemini_model: str
    claude_model: str
    bedrock_model: str
    aws_region: str | None
    aws_profile: str | None
    gemini_api_key: str | None
    anthropic_api_key: str | None
    default_mcp_server: str | None


def _detect_repo_skill_pack_dir() -> Path | None:
    candidate = Path(__file__).resolve().parents[1] / "specs" / "skills" / "openclaw-omni"
    if candidate.exists() and candidate.is_dir():
        return candidate
    return None


def _read_json_object(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _get_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _pick_str(env_name: str, cfg: dict[str, object], key: str, default: str | None = None) -> str | None:
    env_value = _get_str(os.environ.get(env_name))
    if env_value is not None:
        return env_value
    cfg_value = _get_str(cfg.get(key))
    if cfg_value is not None:
        return cfg_value
    return default


def _pick_path(env_name: str, cfg: dict[str, object], key: str, default: Path) -> tuple[Path, bool]:
    env_value = _get_str(os.environ.get(env_name))
    if env_value is not None:
        return Path(env_value).expanduser(), True

    cfg_value = _get_str(cfg.get(key))
    if cfg_value is not None:
        return Path(cfg_value).expanduser(), True

    return default.expanduser(), False


def _pick_str_list(cfg: dict[str, object], key: str) -> tuple[str, ...]:
    raw = cfg.get(key)
    if isinstance(raw, list):
        return tuple(item.strip() for item in raw if isinstance(item, str) and item.strip())
    if isinstance(raw, str):
        return tuple(item.strip() for item in raw.split(",") if item.strip())
    return ()


def build_default_config_payload(data_dir: Path) -> dict[str, object]:
    expanded = data_dir.expanduser()
    return {
        "default_provider": "gemini",
        "gemini_model": "gemini-2.0-flash",
        "claude_model": "claude-3-5-sonnet-latest",
        "bedrock_model": "anthropic.claude-3-5-sonnet-20240620-v1:0",
        "default_profile": None,
        "default_context_providers": [],
        "default_mcp_server": None,
        "aws_region": None,
        "aws_profile": None,
        "skills_dir": str(expanded / "skills"),
        "hooks_file": str(expanded / "hooks.json"),
        "guardrails_file": str(expanded / "guardrails.json"),
        "plugins_dir": str(expanded / "plugins"),
        "flows_dir": str(expanded / "flows"),
        "profiles_dir": str(expanded / "profiles"),
    }


def bootstrap_data_dir(config: AppConfig, *, overwrite: bool = False) -> dict[str, tuple[Path, str]]:
    status: dict[str, tuple[Path, str]] = {}

    for key, directory in {
        "data_dir": config.data_dir,
        "skills_dir": config.skills_dir,
        "plugins_dir": config.plugins_dir,
        "flows_dir": config.flows_dir,
        "profiles_dir": config.profiles_dir,
    }.items():
        existed = directory.exists()
        directory.mkdir(parents=True, exist_ok=True)
        status[key] = (directory, "exists" if existed else "created")

    if config.history_file.exists():
        status["history_file"] = (config.history_file, "exists")
    else:
        config.history_file.parent.mkdir(parents=True, exist_ok=True)
        config.history_file.touch()
        status["history_file"] = (config.history_file, "created")

    mcp_default = {
        "filesystem": "npx -y @modelcontextprotocol/server-filesystem .",
        "memory": "npx -y @modelcontextprotocol/server-memory",
    }
    if overwrite or not config.mcp_servers_file.exists():
        config.mcp_servers_file.parent.mkdir(parents=True, exist_ok=True)
        config.mcp_servers_file.write_text(
            json.dumps(mcp_default, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        status["mcp_servers_file"] = (config.mcp_servers_file, "overwritten" if overwrite else "created")
    else:
        status["mcp_servers_file"] = (config.mcp_servers_file, "exists")

    hooks_default = {
        "profile": "sre-engineering-generic-v1",
        "notes": [
            "All hooks are intentionally disabled by default.",
            "Enable only hooks you trust in your environment.",
            "Set stop_on_error=true only for strict policy checks.",
        ],
        "hooks": [],
    }
    if overwrite or not config.hooks_file.exists():
        config.hooks_file.parent.mkdir(parents=True, exist_ok=True)
        config.hooks_file.write_text(
            json.dumps(hooks_default, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        status["hooks_file"] = (config.hooks_file, "overwritten" if overwrite else "created")
    else:
        status["hooks_file"] = (config.hooks_file, "exists")

    guardrails_default = {"rules": []}
    if overwrite or not config.guardrails_file.exists():
        config.guardrails_file.parent.mkdir(parents=True, exist_ok=True)
        config.guardrails_file.write_text(
            json.dumps(guardrails_default, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        status["guardrails_file"] = (config.guardrails_file, "overwritten" if overwrite else "created")
    else:
        status["guardrails_file"] = (config.guardrails_file, "exists")

    default_config_payload = build_default_config_payload(config.data_dir)
    if overwrite or not config.config_file.exists():
        config.config_file.parent.mkdir(parents=True, exist_ok=True)
        config.config_file.write_text(
            json.dumps(default_config_payload, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        status["config_file"] = (config.config_file, "overwritten" if overwrite else "created")
    else:
        status["config_file"] = (config.config_file, "exists")

    return status


def load_config() -> AppConfig:
    data_dir = Path(os.environ.get("OMNI_DATA_DIR", Path.home() / ".omni")).expanduser()
    config_file = Path(os.environ.get("OMNI_CONFIG_FILE", data_dir / "config.json")).expanduser()
    file_config = _read_json_object(config_file)

    history_file = data_dir / "history.jsonl"
    mcp_servers_file = data_dir / "mcp_servers.json"

    skills_dir, has_custom_skills_dir = _pick_path(
        "OMNI_SKILLS_DIR",
        file_config,
        "skills_dir",
        data_dir / "skills",
    )

    extra_skills_dirs: tuple[Path, ...] = ()
    if not has_custom_skills_dir:
        repo_skill_pack = _detect_repo_skill_pack_dir()
        if repo_skill_pack is not None and repo_skill_pack != skills_dir:
            extra_skills_dirs = (repo_skill_pack,)

    hooks_file, _ = _pick_path("OMNI_HOOKS_FILE", file_config, "hooks_file", data_dir / "hooks.json")
    plugins_dir, _ = _pick_path("OMNI_PLUGINS_DIR", file_config, "plugins_dir", data_dir / "plugins")
    flows_dir, _ = _pick_path("OMNI_FLOWS_DIR", file_config, "flows_dir", data_dir / "flows")
    profiles_dir, _ = _pick_path("OMNI_PROFILES_DIR", file_config, "profiles_dir", data_dir / "profiles")
    guardrails_file, _ = _pick_path(
        "OMNI_GUARDRAILS_FILE",
        file_config,
        "guardrails_file",
        data_dir / "guardrails.json",
    )

    context_env = os.environ.get("OMNI_CONTEXT_PROVIDERS")
    if isinstance(context_env, str) and context_env.strip():
        default_context_providers = tuple(item.strip() for item in context_env.split(",") if item.strip())
    else:
        default_context_providers = _pick_str_list(file_config, "default_context_providers")

    default_profile = _pick_str("OMNI_PROFILE", file_config, "default_profile")

    aws_region = (
        _get_str(os.environ.get("AWS_REGION"))
        or _get_str(os.environ.get("AWS_DEFAULT_REGION"))
        or _pick_str("OMNI_AWS_REGION", file_config, "aws_region")
    )

    aws_profile = _get_str(os.environ.get("AWS_PROFILE")) or _pick_str("OMNI_AWS_PROFILE", file_config, "aws_profile")

    default_provider = _pick_str("OMNI_AI_PROVIDER", file_config, "default_provider", "gemini") or "gemini"
    gemini_model = _pick_str("OMNI_GEMINI_MODEL", file_config, "gemini_model", "gemini-2.0-flash") or "gemini-2.0-flash"
    claude_model = (
        _pick_str("OMNI_CLAUDE_MODEL", file_config, "claude_model", "claude-3-5-sonnet-latest")
        or "claude-3-5-sonnet-latest"
    )
    bedrock_model = (
        _pick_str(
            "OMNI_BEDROCK_MODEL",
            file_config,
            "bedrock_model",
            "anthropic.claude-3-5-sonnet-20240620-v1:0",
        )
        or "anthropic.claude-3-5-sonnet-20240620-v1:0"
    )

    return AppConfig(
        config_file=config_file,
        data_dir=data_dir,
        history_file=history_file,
        mcp_servers_file=mcp_servers_file,
        skills_dir=skills_dir,
        extra_skills_dirs=extra_skills_dirs,
        hooks_file=hooks_file,
        plugins_dir=plugins_dir,
        flows_dir=flows_dir,
        profiles_dir=profiles_dir,
        guardrails_file=guardrails_file,
        default_profile=default_profile,
        default_context_providers=default_context_providers,
        default_provider=default_provider.lower(),
        gemini_model=gemini_model,
        claude_model=claude_model,
        bedrock_model=bedrock_model,
        aws_region=aws_region,
        aws_profile=aws_profile,
        gemini_api_key=os.environ.get("GEMINI_API_KEY"),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY"),
        default_mcp_server=_pick_str("OMNI_MCP_SERVER", file_config, "default_mcp_server"),
    )


def load_mcp_servers(servers_file: Path) -> dict[str, str]:
    if not servers_file.exists():
        return {}
    try:
        payload = json.loads(servers_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    output: dict[str, str] = {}
    for key, value in payload.items():
        if isinstance(key, str) and isinstance(value, str) and key.strip() and value.strip():
            output[key.strip()] = value.strip()
    return output
