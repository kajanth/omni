from __future__ import annotations

from pathlib import Path
import json
import subprocess
import tempfile

from omnitool.ai.base import AIProvider, AIResponse


class BedrockProvider(AIProvider):
    name = "bedrock"

    def __init__(self, model: str, aws_region: str | None = None, aws_profile: str | None = None) -> None:
        if not model.strip():
            raise ValueError("OMNI_BEDROCK_MODEL is required for Bedrock provider")
        self._model = model.strip()
        self._aws_region = aws_region.strip() if isinstance(aws_region, str) and aws_region.strip() else None
        self._aws_profile = aws_profile.strip() if isinstance(aws_profile, str) and aws_profile.strip() else None

    def _build_body(self, prompt: str, max_tokens: int, temperature: float) -> dict:
        model = self._model.lower()
        if model.startswith("anthropic."):
            return {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
        if model.startswith("amazon.titan"):
            return {
                "inputText": prompt,
                "textGenerationConfig": {
                    "maxTokenCount": max_tokens,
                    "temperature": temperature,
                },
            }
        return {
            "inputText": prompt,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

    def ask(self, prompt: str, *, max_tokens: int = 800, temperature: float = 0.2) -> AIResponse:
        payload = self._build_body(prompt, max_tokens, temperature)

        with tempfile.TemporaryDirectory(prefix="omni-bedrock-") as tmp:
            out_path = Path(tmp) / "response.json"
            cmd = [
                "aws",
                "bedrock-runtime",
                "invoke-model",
                "--model-id",
                self._model,
                "--content-type",
                "application/json",
                "--accept",
                "application/json",
                "--body",
                json.dumps(payload, ensure_ascii=True),
                "--cli-binary-format",
                "raw-in-base64-out",
                str(out_path),
            ]

            if self._aws_region:
                cmd.extend(["--region", self._aws_region])
            if self._aws_profile:
                cmd.extend(["--profile", self._aws_profile])

            proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or "aws bedrock invocation failed").strip()
                raise RuntimeError(detail)

            if not out_path.exists():
                raise RuntimeError("bedrock invocation returned no output body")

            raw = json.loads(out_path.read_text(encoding="utf-8"))

        text = ""
        if isinstance(raw, dict):
            content = raw.get("content")
            if isinstance(content, list):
                chunks: list[str] = []
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        value = str(item.get("text") or "").strip()
                        if value:
                            chunks.append(value)
                text = "\n".join(chunks).strip()

            if not text:
                outputs = raw.get("results")
                if isinstance(outputs, list) and outputs:
                    first = outputs[0]
                    if isinstance(first, dict):
                        text = str(first.get("outputText") or "").strip()

            if not text:
                text = str(raw.get("outputText") or "").strip()

        if not text:
            raise RuntimeError("Bedrock response did not include text")

        return AIResponse(text=text)
