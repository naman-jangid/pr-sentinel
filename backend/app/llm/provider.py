"""Provider abstraction. One structured call; the caller retries once on schema errors."""

from __future__ import annotations

import json
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.schemas.ai import TokenUsage


class LLMError(Exception):
    """A provider failure with a stable code. Messages never contain credentials."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class LLMSchemaError(LLMError):
    def __init__(self, message: str, usage: TokenUsage | None = None) -> None:
        super().__init__("schema_error", message)
        self.usage = usage or TokenUsage()


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate_structured[T: BaseModel](
        self, system: str, user: str, schema: type[T]
    ) -> tuple[T, TokenUsage]: ...


def parse_structured[T: BaseModel](
    text: str, schema: type[T], usage: TokenUsage | None = None
) -> T:
    """Parse model text into the schema; tolerate a fenced ```json block, nothing else."""
    body = text.strip()
    if body.startswith("```"):
        body = body.strip("`")
        body = body.removeprefix("json").strip()
    try:
        return schema.model_validate(json.loads(body))
    except (ValueError, ValidationError) as exc:
        raise LLMSchemaError(str(exc)[:1500], usage) from exc


def schema_text(schema: type[BaseModel]) -> str:
    return json.dumps(schema.model_json_schema(), separators=(",", ":"))
