# Omni Agent Requirements

This folder captures implementation-oriented requirements for the `omni` Swissknife CLI, with focus on agentic and governed automation.

## Scope

`omni` must provide:

- fuzzy selection workflows (`fzf` + AI-assisted ranking)
- provider abstraction across Gemini, Claude, and Bedrock
- reusable skills and agent templates
- MCP stdio access for tool discovery and invocation
- policy and automation controls (guardrails + hooks)
- extensibility (plugins, context providers, profiles, flows)

## Runtime and Packaging

- Python `>=3.10`
- console entrypoint: `omni`
- install method: editable and wheel-compatible (`setuptools`)

## Governance and Guardrails

- Guardrails support actions: `deny`, `warn`, `allow`
- Rules are event-scoped (`ai.*`, `mcp.call`, `skills.run`, etc.)
- Conditions support numeric and membership operators
- Automatic guardrail evaluation is enabled by default

## Hooks

- Lifecycle phases: `pre`, `post`, `both`
- Event pattern matching with wildcard support
- Blocking mode supported with `stop_on_error`
- Hook context is serialized into env for command-side logic

## Provider Requirements

- Gemini via HTTP API key (`GEMINI_API_KEY`)
- Claude via HTTP API key (`ANTHROPIC_API_KEY`)
- Bedrock via AWS CLI (`aws bedrock-runtime invoke-model`)

## Plugin and Flow Requirements

- Plugin manifests discoverable from `~/.omni/plugins/*.json`
- Optional plugin entry points via `omni.plugins`
- Flow templates support `{{state_key}}` substitution
- Flow step kinds include `context`, `ai`, `skill`, `tool`, `mcp`, `plugin-command`, `command`

## Acceptance Criteria

- `omni --help` shows all command groups.
- `omni skills list` includes builtin skills.
- `omni hooks scaffold` and `omni guardrails scaffold` create starter files.
- `omni flow scaffold <name>` creates executable flow JSON.
- `omni mcp servers|tools|call` work against configured MCP server entries.
