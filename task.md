# Remaining Tasks

## Goal

Finish integration of the OpenClaw skill port so it is production-ready in omni.

## Tasks

- [ ] Install and activate the generated skill pack in runtime config.
  - Copy/link `specs/skills/openclaw-omni/*` into `~/.omni/skills/` OR set `OMNI_SKILLS_DIR` permanently.
  - Copy/link `specs/plugins/openclaw-runtime-bridge.json` into `~/.omni/plugins/`.
  - Verify with `omni skills list` and `omni plugins list`.

- [ ] Replace bridge draft with concrete runtime commands for the 8 runtime-dependent skills.
  - Skills: `bluebubbles`, `discord`, `slack`, `voice-call`, `canvas`, `coding-agent`, `gh-issues`, `healthcheck`.
  - Ensure command contracts match currently supported OpenClaw CLI behavior.
  - Add safe failure messages when OpenClaw runtime is missing.

- [ ] Add validation checks for adapted skills that include bundled resources.
  - Skills: `1password`, `himalaya`, `model-usage`, `nano-banana-pro`, `openai-image-gen`, `openai-whisper-api`, `sherpa-onnx-tts`, `skill-creator`, `tmux`, `video-frames`.
  - Verify referenced helper paths resolve correctly under `OMNI_SKILLS_DIR`.
  - Smoke-test at least one command/example per adapted skill.

- [ ] Add sync automation from `openclaw/skills` to `specs/skills/openclaw-omni`.
  - Create a script (for example `scripts/sync_openclaw_skills.py`) to regenerate ported files.
  - Include idempotent behavior and a clear summary of created/updated/deleted files.
  - Add a documented command in `README.md` for running the sync.

- [ ] Add test coverage and verification commands.
  - Parser/load tests for generated skill frontmatter and descriptions.
  - Validation of plugin manifest schema compatibility.
  - End-to-end check: `omni skills list`, `omni skills show <skill>`, and one sample `omni skills run` dry path.

- [ ] Final documentation pass.
  - Keep `README.md`, `specs/skills/openclaw-omni/README.md`, and `specs/skills/openclaw-omni/PORTING_MATRIX.md` in sync.
  - Add a short "Known Limitations" section for runtime-dependent skills.

## Done Definition

All tasks above are complete when:

1. Ported skills are discoverable in omni without manual edits.
2. Runtime-dependent skills have executable plugin command paths (not only draft placeholders).
3. Sync script and docs allow repeatable regeneration.
4. Validation/tests pass with no lint or parser errors.
