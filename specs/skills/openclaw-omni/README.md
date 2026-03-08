# OpenClaw Omni Skill Pack

This directory contains OpenClaw skills ported into omni-compatible skill files.

## Contents

- 44 ported omni skill files (`*.md`)
- Helper resources for 10 adapted skills in sibling directories
- Excludes 8 runtime-dependent skills that require OpenClaw-specific tools

## Runtime-dependent Skills (not directly ported)

- `bluebubbles`
- `discord`
- `slack`
- `voice-call`
- `canvas`
- `coding-agent`
- `gh-issues`
- `healthcheck`

A draft bridge plugin manifest for these is available at:

- `specs/plugins/openclaw-runtime-bridge.json`

## Use This Pack

In this repository (editable install), this pack is auto-discovered by omni. Just run:

```bash
omni skills list
```

If you run omni outside this repo checkout, set `OMNI_SKILLS_DIR` to this directory:

```bash
export OMNI_SKILLS_DIR="/home/kajanth/projects/CLI/Nfzf/specs/skills/openclaw-omni"
omni skills list
```

Or copy the files into your default `~/.omni/skills/` directory.

## Adapted Skills With Bundled Files

These skills include helper scripts/references and expect files under:
`$OMNI_SKILLS_DIR/<skill>/...`

- `1password`
- `himalaya`
- `model-usage`
- `nano-banana-pro`
- `openai-image-gen`
- `openai-whisper-api`
- `sherpa-onnx-tts`
- `skill-creator`
- `tmux`
- `video-frames`
