# OpenClaw -> omni Porting Matrix

## Summary

- Directly ported skills: 34
- Adapted skills with bundled files: 10
- Runtime-dependent skills (bridge draft only): 8

## Directly Ported (34)

- `apple-notes`
- `apple-reminders`
- `bear-notes`
- `blogwatcher`
- `blucli`
- `camsnap`
- `clawhub`
- `eightctl`
- `gemini`
- `gifgrep`
- `github`
- `gog`
- `goplaces`
- `imsg`
- `mcporter`
- `nano-pdf`
- `notion`
- `obsidian`
- `openai-whisper`
- `openhue`
- `oracle`
- `ordercli`
- `peekaboo`
- `sag`
- `session-logs`
- `songsee`
- `sonoscli`
- `spotify-player`
- `summarize`
- `things-mac`
- `trello`
- `wacli`
- `weather`
- `xurl`

## Adapted With Bundled Files (10)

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

These skills include helper directories under `specs/skills/openclaw-omni/<skill>/...` and were updated to reference:
`$OMNI_SKILLS_DIR/<skill>/...`

## Runtime-Dependent (Bridge Draft)

- `bluebubbles`
- `discord`
- `slack`
- `voice-call`
- `canvas`
- `coding-agent`
- `gh-issues`
- `healthcheck`

Draft bridge plugin:

- `specs/plugins/openclaw-runtime-bridge.json`
