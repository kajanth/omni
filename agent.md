# Omni Agent Contract

This file defines the required baseline contract for agentic usage in `omni`.

## Purpose

- Provide a portable, implementation-ready requirements artifact for `omni` agent behavior.
- Define mandatory capabilities, control/safety constraints, runtime requirements, and acceptance checks.

## Scope

The agent runtime must support:

- Fuzzy selection workflows (`fzf` + AI-assisted ranking).
- Provider abstraction across `gemini`, `claude`, and `bedrock`.
- Reusable skills and lightweight agent templates.
- MCP stdio access for server discovery, tool discovery, ping, and invocation.
- Governance controls (`guardrails` + command lifecycle `hooks`).
- Extensibility via plugins, context providers, profiles, and multi-step flows.

## Runtime And Packaging Requirements

- Python runtime: `>=3.10`.
- Console entrypoint: `omni`.
- Packaging: editable install and wheel-compatible via `setuptools`.

## Required Functional Capabilities

- AI providers: `gemini`, `claude`, `bedrock`.
- Skills from builtin + file + plugin sources.
- Hook lifecycle phases: `pre`, `post`, `both`.
- Event pattern matching with wildcard support.
- Guardrail policy actions: `deny`, `warn`, `allow`.
- MCP operations: server listing, tool listing, ping, call.
- Plugin extension points: commands, skills, context providers, hooks.
- Profiles that override runtime defaults.
- Flow pipelines with step kinds:
  - `context`
  - `ai`
  - `skill`
  - `tool`
  - `mcp`
  - `plugin-command`
  - `command`

## Safety And Control Requirements

- Guardrails evaluate before command execution unless explicitly disabled.
- Hooks can be non-blocking or blocking via `stop_on_error`.
- Blocking policy decisions must fail execution with non-zero status.
- Users can disable automation with `--no-hooks` and `--no-guardrails`.

## Provider Requirements

- Gemini: `GEMINI_API_KEY`.
- Claude: `ANTHROPIC_API_KEY`.
- Bedrock: AWS CLI invocation path with inherited AWS auth chain.

## Data And Config Paths

Defaults (unless overridden):

- Data root: `~/.omni`
- `~/.omni/history.jsonl`
- `~/.omni/mcp_servers.json`
- `~/.omni/hooks.json`
- `~/.omni/guardrails.json`
- `~/.omni/skills/`
- `~/.omni/plugins/`
- `~/.omni/flows/`
- `~/.omni/profiles/`

Primary environment overrides:

- `OMNI_DATA_DIR`
- `OMNI_SKILLS_DIR`
- `OMNI_HOOKS_FILE`
- `OMNI_GUARDRAILS_FILE`
- `OMNI_PLUGINS_DIR`
- `OMNI_FLOWS_DIR`
- `OMNI_PROFILES_DIR`
- `OMNI_AI_PROVIDER`
- `OMNI_MCP_SERVER`

## Skill Source Contract

Skill sources are expected to resolve from:

- Builtin skills.
- Local writable skills directory (`~/.omni/skills` by default).
- Plugin-provided skills.
- Repository skill pack auto-discovery when available:
  - `specs/skills/openclaw-omni/`

Note: `OMNI_SKILLS_DIR` remains a hard override when set.

## Governance Profiles Included In Repo

- Baseline guardrails: `specs/agent/guardrails.policy.json`
- Baseline hooks profile: `specs/agent/hooks.profile.json`

Guardrails baseline includes examples for:

- Deny dangerous MCP delete/shell-style calls.
- Deny excessive token budgets.
- Warn on high temperature.
- Deny empty agent/skill goals.

Hooks baseline includes examples for:

- Pre/post audit logging.
- Blocking pre-checks for dangerous MCP tools.
- Blocking token-budget policy.
- Post-run non-zero status notifications.

## Plugin And Flow Requirements

- Plugin manifests are discoverable from `~/.omni/plugins/*.json`.
- Optional Python plugin entry points are discoverable via `omni.plugins`.
- Flow templates support `{{state_key}}` substitution.
- Flow execution supports chained stateful step orchestration.

## Acceptance Criteria

The following checks must pass:

1. `omni --help` shows all command groups.
2. `omni skills list` includes builtin skills.
3. `omni hooks scaffold` and `omni guardrails scaffold` create starter files.
4. `omni flow scaffold <name>` creates executable flow JSON.
5. `omni mcp servers`, `omni mcp tools`, and `omni mcp call` work with configured MCP servers.

## Non-Goals

- No hard dependency on external orchestration frameworks.
- No provider-specific prompt lock-in.
- No server-side state requirement.

## References

- `specs/agent/requirements.md`
- `specs/agent/requirements`
- `specs/agent/guardrails.policy.json`
- `specs/agent/hooks.profile.json`
- `README.md`
