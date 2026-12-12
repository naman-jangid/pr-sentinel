"""Gemini via its REST API, through the allowlisted SafeHttpClient (no SDK, decision D13).

The API key goes in the `x-goog-api-key` header, never in the URL, logs or errors.
Temperature 0, JSON output constrained by the response schema; no tools.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, SecretStr

from app.core.http import OutboundRequestError, SafeHttpClient
from app.llm.provider import LLMError, parse_structured
from app.schemas.ai import TokenUsage

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
_MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9.\-]{1,80}$")


class GeminiProvider:
    name = "gemini"

    def __init__(
        self, http: SafeHttpClient, api_key: SecretStr, model: str, max_output_tokens: int
    ) -> None:
        if not _MODEL_RE.match(model):
            raise ValueError("GEMINI_MODEL must be a plain model id such as a Flash-tier model")
        self._http = http
        self._key = api_key
        self.model = model
        self._max_output = max_output_tokens
        self._use_schema = True  # dropped if the API rejects the JSON schema

    def _payload(self, system: str, user: str, schema: type[BaseModel]) -> dict[str, Any]:
        config: dict[str, Any] = {
            "temperature": 0,
            "maxOutputTokens": self._max_output,
            "responseMimeType": "application/json",
        }
        if self._use_schema:
            config["responseJsonSchema"] = schema.model_json_schema()
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": config,
        }

    async def generate_structured[T: BaseModel](
        self, system: str, user: str, schema: type[T]
    ) -> tuple[T, TokenUsage]:
        url = f"{API_ROOT}/{self.model}:generateContent"
        headers = {"x-goog-api-key": self._key.get_secret_value()}
        try:
            data, _ = await self._http.post_json(
                url, self._payload(system, user, schema), headers=headers
            )
        except OutboundRequestError as exc:
            if exc.status == 400 and self._use_schema:
                # Older API versions reject parts of JSON Schema; the prompt carries the schema
                # and the output is validated locally either way.
                self._use_schema = False
                return await self.generate_structured(system, user, schema)
            raise LLMError(exc.code, str(exc)) from exc
        return extract(data, schema)


def extract[T: BaseModel](data: Any, schema: type[T]) -> tuple[T, TokenUsage]:
    if not isinstance(data, dict):
        raise LLMError("invalid_response", "response is not a JSON object")
    meta = data.get("usageMetadata") or {}
    usage = TokenUsage(input=meta.get("promptTokenCount"), output=meta.get("candidatesTokenCount"))
    feedback = data.get("promptFeedback") or {}
    if feedback.get("blockReason"):
        raise LLMError("blocked", f"prompt blocked: {feedback['blockReason']}")
    candidates = data.get("candidates") or []
    if not candidates:
        raise LLMError("empty", "no candidates returned")
    candidate = candidates[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
    if not text:
        reason = candidate.get("finishReason", "unknown")
        raise LLMError("empty", f"no text returned (finish reason {reason})")
    return parse_structured(text, schema, usage), usage
