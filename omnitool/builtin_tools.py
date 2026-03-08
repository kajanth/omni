from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid


TOOL_HELP: dict[str, str] = {
    "now": "Print ISO timestamp (UTC).",
    "uuid": "Generate a UUID v4.",
    "sha256": "Hash text or file content. Usage: sha256 [text] or sha256 --file <path>",
    "json-pretty": "Pretty-print JSON from arg or stdin.",
    "json-compact": "Compact JSON from arg or stdin.",
    "lines": "Count input lines from stdin or arg.",
}


def list_tools() -> list[tuple[str, str]]:
    return sorted(TOOL_HELP.items(), key=lambda pair: pair[0])


def _consume_text(args: list[str], stdin_text: str) -> str:
    arg_text = " ".join(args).strip()
    if arg_text:
        return arg_text
    return stdin_text.strip()


def run_tool(name: str, args: list[str], stdin_text: str = "") -> str:
    tool = name.strip().lower()

    if tool == "now":
        return datetime.now(timezone.utc).isoformat()

    if tool == "uuid":
        return str(uuid.uuid4())

    if tool == "sha256":
        if len(args) >= 2 and args[0] == "--file":
            payload = Path(args[1]).read_bytes()
        else:
            text = _consume_text(args, stdin_text)
            if not text:
                raise ValueError("sha256 requires input text or --file <path>")
            payload = text.encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    if tool in {"json-pretty", "json-compact"}:
        raw = _consume_text(args, stdin_text)
        if not raw:
            raise ValueError(f"{tool} requires JSON input")
        obj = json.loads(raw)
        if tool == "json-pretty":
            return json.dumps(obj, indent=2, ensure_ascii=True)
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=True)

    if tool == "lines":
        raw = _consume_text(args, stdin_text)
        if not raw:
            return "0"
        return str(len(raw.splitlines()))

    raise ValueError(f"unknown tool: {name}")
