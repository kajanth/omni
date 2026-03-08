from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import json


@dataclass(frozen=True)
class HistoryEntry:
    ts: str
    key: str
    value: str


def append_history(history_file: Path, key: str, value: str) -> None:
    history_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ts": datetime.now(tz=timezone.utc).isoformat(),
        "key": key,
        "value": value,
    }
    with history_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=True) + "\n")


def load_history(history_file: Path, key: str | None = None, limit: int = 200) -> list[HistoryEntry]:
    if not history_file.exists():
        return []

    rows: list[HistoryEntry] = []
    with history_file.open("r", encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                entry = HistoryEntry(ts=obj["ts"], key=obj["key"], value=obj["value"])
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
            if key and entry.key != key:
                continue
            rows.append(entry)

    rows.reverse()
    return rows[: max(0, limit)]
