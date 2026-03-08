---
name: video-frames
description: Extract frames or short clips from videos using ffmpeg.
tags: openclaw,ported
---

## Omni Port Note

This skill includes bundled helper files under `${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/video-frames/...`.
If you use this pack in a custom directory, set `OMNI_SKILLS_DIR` accordingly.

# Video Frames (ffmpeg)

Extract a single frame from a video, or create quick thumbnails for inspection.

## Quick start

First frame:

```bash
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/video-frames/scripts/frame.sh /path/to/video.mp4 --out /tmp/frame.jpg
```

At a timestamp:

```bash
${OMNI_SKILLS_DIR:-$HOME/.omni/skills}/video-frames/scripts/frame.sh /path/to/video.mp4 --time 00:00:10 --out /tmp/frame-10s.jpg
```

## Notes

- Prefer `--time` for "what is happening around here?".
- Use a `.jpg` for quick share; use `.png` for crisp UI frames.
