from __future__ import annotations

import json
import urllib.error
import urllib.request


class AIHttpError(RuntimeError):
    """Raised when provider HTTP calls fail."""


def post_json(url: str, payload: dict, headers: dict[str, str], timeout: int = 45) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url=url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        raise AIHttpError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise AIHttpError(f"network error: {exc.reason}") from exc
