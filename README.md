# omni

`omni` is a Swissknife CLI for engineers and SREs.

It combines:

- `fzf`-based pick workflows
- AI providers (`gemini`, `claude`, `bedrock`)
- reusable skills and lightweight agents
- MCP server access over stdio
- plugin commands/skills/context providers/hooks
- profile-based runtime overrides
- policy guardrails and Kiro-style pre/post hooks
- multi-step flow automation

## Requirements

- Python 3.10+
- `fzf` available in `PATH` for `omni fzf ...` and `omni ai pick ...`
- Optional provider credentials:
  - Gemini: `GEMINI_API_KEY`
  - Claude: `ANTHROPIC_API_KEY`
  - Bedrock: AWS CLI auth (`aws configure`), optional `AWS_PROFILE`, `AWS_REGION`

## Install

```bash
pip install -e .
```

One-step repo bootstrap (recommended):

```bash
./setup.sh
```

After install, use:

```bash
omni --help
```

Bootstrap local runtime defaults (recommended):

```bash
omni init
```

## Quick Start

Run fuzzy pick over files:

```bash
omni fzf pick --from-files
```

Ask AI directly:

```bash
omni ai ask "Summarize current git risk in 5 bullets" --provider bedrock
```

AI-assisted fuzzy selection:

```bash
git diff --name-only | omni ai pick "find risky files for release" --provider claude
```

List and run skills:

```bash
omni skills list
omni skills run incident-commander "Coordinate an API outage response" --provider gemini
```

Run a skill as executable code (agent behavior implemented in-app):

```bash
omni skills run my-skill "Collect current incident facts" --engine code
```

Enable shell completion (bash/zsh):

```bash
# One-shot for current shell
eval "$(omni completion --shell bash)"

# Persist for bash
echo 'eval "$(omni completion --shell bash)"' >> ~/.bashrc

# Persist for zsh
echo 'eval "$(omni completion --shell zsh)"' >> ~/.zshrc
```

## Command Groups

- `omni fzf ...`: `pick`, `history`
- `omni init`: bootstrap `~/.omni` defaults (dirs + baseline JSON files)
- `omni completion`: generate shell completion registration code
- `omni ai ...`: `ask`, `pick`
- `omni tools ...`: `list`, `run`
- `omni agents ...`: `list`, `run`
- `omni skills ...`: `list`, `show`, `scaffold`, `run`, `test`
- `omni hooks ...`: `list`, `scaffold`, `run`
- `omni mcp ...`: `servers`, `ping`, `tools`, `call`
- `omni plugins ...`: `list`, `commands`, `skills`, `run`
- `omni context ...`: `list`, `collect`
- `omni profiles ...`: `list`, `show`, `scaffold`
- `omni guardrails ...`: `list`, `scaffold`, `check`
- `omni flow ...`: `list`, `show`, `scaffold`, `run`

## Core Config Paths

Default data root is `~/.omni` (override with `OMNI_DATA_DIR`).

Key files/directories:

- `~/.omni/config.json`
- `~/.omni/history.jsonl`
- `~/.omni/mcp_servers.json`
- `~/.omni/hooks.json`
- `~/.omni/guardrails.json`
- `~/.omni/skills/`
- `~/.omni/plugins/`
- `~/.omni/flows/`
- `~/.omni/profiles/`

## Bootstrap ~/.omni Once

Create baseline folders/files with safe defaults:

```bash
omni init
```

This creates (when missing):

- `~/.omni/config.json` (non-secret runtime defaults)
- `~/.omni/history.jsonl`
- `~/.omni/mcp_servers.json`
- `~/.omni/hooks.json`
- `~/.omni/guardrails.json`
- `~/.omni/skills/`, `~/.omni/plugins/`, `~/.omni/flows/`, `~/.omni/profiles/`

Re-generate baseline JSON files if needed:

```bash
omni init --overwrite
```

## Environment Variables

Use env vars primarily for secrets and cloud auth:

- `GEMINI_API_KEY`
- `ANTHROPIC_API_KEY`
- `AWS_PROFILE`, `AWS_REGION` (Bedrock/AWS auth)

Optional advanced overrides (prefer `~/.omni/config.json` for normal setup):

- `OMNI_AI_PROVIDER` (`gemini`, `claude`, `bedrock`)
- `OMNI_GEMINI_MODEL`
- `OMNI_CLAUDE_MODEL`
- `OMNI_BEDROCK_MODEL`
- `OMNI_MCP_SERVER`
- `OMNI_PROFILE`
- `OMNI_CONFIG_FILE`
- `OMNI_DATA_DIR`
- `OMNI_SKILLS_DIR`
- `OMNI_HOOKS_FILE`
- `OMNI_GUARDRAILS_FILE`
- `OMNI_PLUGINS_DIR`
- `OMNI_FLOWS_DIR`
- `OMNI_PROFILES_DIR`
- `OMNI_AWS_PROFILE`
- `OMNI_AWS_REGION`

## Executable Skills

Skills can now run real commands, not only AI prompt text.

Scaffold a command-backed skill with starter script:

```bash
omni skills scaffold my-skill --description "Deterministic agent task" --executable
```

Choose scaffolded script type:

```bash
omni skills scaffold my-skill --executable --executable-shell python
omni skills scaffold my-skill --executable --executable-shell bash
```

Add optional frontmatter fields in a custom skill file:

```md
---
name: my-skill
description: Run deterministic skill logic
tags: custom
command: python scripts/run.py
command_timeout_seconds: 90
---
```

Runtime behavior:

- `--engine auto` (default): execute `command` if present, otherwise use AI prompt mode.
- `--engine code`: require and execute `command`.
- `--engine ai`: always use AI prompt mode.

Smoke-test executable skills:

```bash
omni skills test my-skill --engine code --show-command
```

When command mode runs, omni sets these env vars for your script:

- `OMNI_SKILL_NAME`
- `OMNI_SKILL_GOAL`
- `OMNI_SKILL_CONTEXT`
- `OMNI_SKILL_FILE` (when file-backed)

## MCP Example

Create `~/.omni/mcp_servers.json`:

```json
{
  "filesystem": "npx -y @modelcontextprotocol/server-filesystem .",
  "memory": "npx -y @modelcontextprotocol/server-memory"
}
```

Then:

```bash
omni mcp servers
omni mcp tools --server filesystem
omni mcp call read_file --server filesystem --args-json '{"path":"README.md"}'
```

## Plugin Manifest Example

Put a file like `~/.omni/plugins/demo.json`:

```json
{
  "name": "demo",
  "version": "0.1.0",
  "description": "Example plugin",
  "commands": [
    {
      "name": "demo.echo",
      "description": "Echo args",
      "command": "python -c \"import sys; print(' '.join(sys.argv[1:]))\" {args}"
    }
  ],
  "skills": [
    {
      "name": "demo-skill",
      "description": "Simple plugin skill",
      "instructions": "Return concise bullet points.",
      "tags": ["demo"]
    }
  ],
  "context_providers": [
    {
      "name": "demo-context",
      "description": "Example context provider",
      "command": "echo plugin context"
    }
  ],
  "hooks": [
    {
      "name": "demo-pre-ai",
      "event": "ai.*",
      "phase": "pre",
      "command": "echo plugin hook running",
      "enabled": false
    }
  ]
}
```

## Flows and Guardrails

Scaffold starter files:

```bash
omni flow scaffold risk-flow
omni hooks scaffold
omni guardrails scaffold
```

Run a flow:

```bash
omni flow run risk-flow --goal "Assess release safety" --provider bedrock
```

Use auto enforcement/automation toggles:

```bash
omni --no-hooks --no-guardrails ai ask "quick prompt"
```

## Notes

- Automatic hooks run before and after every command group except `hooks`.
- Automatic guardrails evaluate before command execution except `guardrails`.
- If a blocking hook or deny guardrail triggers, command execution stops.

## OpenClaw Ported Skill Pack

A prebuilt OpenClaw-to-omni skill pack is available in:

- `specs/skills/openclaw-omni/`

It contains 44 ported skills (including 10 skills with bundled helper scripts/references).

In this repository (editable install), omni auto-discovers this pack, so you can run:

```bash
omni skills list
```

If you run omni outside this repo checkout, set:

```bash
export OMNI_SKILLS_DIR="/home/kajanth/projects/CLI/Nfzf/specs/skills/openclaw-omni"
omni skills list
```

Runtime-dependent OpenClaw skills (for example, message/canvas/voice-call flows) are represented with a draft bridge plugin at:

- `specs/plugins/openclaw-runtime-bridge.json`
