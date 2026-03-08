from __future__ import annotations

import json
from pathlib import Path
import subprocess


class MCPError(RuntimeError):
    """Raised when MCP communication fails."""


class MCPStdioClient:
    def __init__(self, server_command: str, *, cwd: Path | None = None) -> None:
        self._server_command = server_command
        self._cwd = cwd
        self._proc: subprocess.Popen[bytes] | None = None
        self._next_id = 1

    def __enter__(self) -> "MCPStdioClient":
        self._proc = subprocess.Popen(
            self._server_command,
            shell=True,
            cwd=str(self._cwd) if self._cwd else None,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._proc.kill()

    def _send(self, payload: dict) -> None:
        if not self._proc or not self._proc.stdin:
            raise MCPError("MCP process is not running")
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self._proc.stdin.write(header + body)
        self._proc.stdin.flush()

    def _read_message(self) -> dict:
        if not self._proc or not self._proc.stdout:
            raise MCPError("MCP process is not running")

        content_length: int | None = None
        while True:
            line = self._proc.stdout.readline()
            if not line:
                stderr = b""
                if self._proc.stderr:
                    stderr = self._proc.stderr.read() or b""
                message = stderr.decode("utf-8", errors="replace").strip()
                raise MCPError(f"MCP stream closed unexpectedly: {message}")
            text = line.decode("ascii", errors="replace").strip()
            if not text:
                break
            if text.lower().startswith("content-length:"):
                _, value = text.split(":", 1)
                content_length = int(value.strip())

        if content_length is None:
            raise MCPError("Missing Content-Length header from MCP server")

        body = self._proc.stdout.read(content_length)
        if not body:
            raise MCPError("MCP server returned empty body")

        try:
            return json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise MCPError("Invalid JSON received from MCP server") from exc

    def notify(self, method: str, params: dict | None = None) -> None:
        payload: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._send(payload)

    def request(self, method: str, params: dict | None = None) -> dict:
        req_id = self._next_id
        self._next_id += 1

        payload: dict = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        self._send(payload)

        while True:
            message = self._read_message()
            if "id" not in message:
                continue
            if message.get("id") != req_id:
                continue
            if "error" in message:
                raise MCPError(f"MCP error: {message['error']}")
            return message.get("result", {})

    def initialize(self) -> dict:
        result = self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "omni", "version": "0.3.0"},
            },
        )
        self.notify("notifications/initialized", {})
        return result

    def ping(self) -> dict:
        return self.request("ping", {})

    def list_tools(self) -> dict:
        return self.request("tools/list", {})

    def call_tool(self, tool_name: str, arguments: dict) -> dict:
        return self.request("tools/call", {"name": tool_name, "arguments": arguments})
