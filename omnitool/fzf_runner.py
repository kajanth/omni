from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess


class FzfError(RuntimeError):
    """Raised when fzf invocation fails."""


def ensure_fzf_exists() -> None:
    if shutil.which("fzf") is None:
        raise FzfError("fzf binary was not found in PATH")


def collect_from_command(command: str, cwd: Path | None = None) -> list[str]:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd) if cwd else None,
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        raise FzfError(f"source command failed: {stderr or exc}") from exc
    return [line for line in proc.stdout.splitlines() if line.strip()]


def collect_files(cwd: Path | None = None) -> list[str]:
    root = cwd or Path.cwd()
    if shutil.which("rg"):
        proc = subprocess.run(
            ["rg", "--files"],
            cwd=str(root),
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return [line for line in proc.stdout.splitlines() if line.strip()]

    files: list[str] = []
    for path, _, names in os.walk(root):
        for name in names:
            abs_path = Path(path) / name
            try:
                rel = abs_path.relative_to(root)
            except ValueError:
                rel = abs_path
            files.append(str(rel))
    return files


def run_fzf(
    candidates: list[str],
    *,
    multi: bool = False,
    query: str | None = None,
    preview: str | None = None,
    header: str | None = None,
    prompt: str | None = None,
    binds: list[str] | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    if not candidates:
        return []

    ensure_fzf_exists()

    cmd = ["fzf"]
    if multi:
        cmd.append("--multi")
    if query:
        cmd.extend(["--query", query])
    if preview:
        cmd.extend(["--preview", preview])
    if header:
        cmd.extend(["--header", header])
    if prompt:
        cmd.extend(["--prompt", prompt])
    for bind in binds or []:
        cmd.extend(["--bind", bind])
    cmd.extend(extra_args or [])

    proc = subprocess.run(
        cmd,
        input="\n".join(candidates) + "\n",
        capture_output=True,
        text=True,
        check=False,
    )

    if proc.returncode in (0, 1, 130):
        return [line for line in proc.stdout.splitlines() if line.strip()]

    stderr = (proc.stderr or "").strip()
    raise FzfError(f"fzf failed with code {proc.returncode}: {stderr}")
