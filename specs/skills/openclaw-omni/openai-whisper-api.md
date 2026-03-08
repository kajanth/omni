---
name: openai-whisper-api
description: Transcribe audio via OpenAI Audio Transcriptions API (Whisper).
tags: openclaw,ported
---

## Omni Port Note

This skill includes bundled helper files under `${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/...`.
If you use this pack in a custom directory, set `OMNI_SKILLS_DIR` accordingly.

# OpenAI Whisper API (curl)

Transcribe an audio file via OpenAI's `/v1/audio/transcriptions` endpoint.

## Quick start

```bash
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/scripts/transcribe.sh /path/to/audio.m4a
```

Defaults:

- Model: `whisper-1`
- Output: `<input>.txt`

## Useful flags

```bash
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/scripts/transcribe.sh /path/to/audio.ogg --model whisper-1 --out /tmp/transcript.txt
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/scripts/transcribe.sh /path/to/audio.m4a --language en
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/scripts/transcribe.sh /path/to/audio.m4a --prompt "Speaker names: Peter, Daniel"
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/openai-whisper-api/scripts/transcribe.sh /path/to/audio.m4a --json --out /tmp/transcript.json
```

## API key

Set `OPENAI_API_KEY`, or configure it in `~/.openclaw/openclaw.json`:

```json5
{
  skills: {
    "openai-whisper-api": {
      apiKey: "OPENAI_KEY_HERE",
    },
  },
}
```
