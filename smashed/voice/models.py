"""Two model providers behind one small interface."""

import json
from collections.abc import AsyncIterator
from typing import Any, Protocol

import anthropic
from google import genai
from google.genai import types as gemini

from smashed.config import Settings

Schema = dict[str, Any]


class ModelFailed(Exception):
    """The model gave nothing we can use. Callers always have a written answer ready."""


class Model(Protocol):
    name: str

    async def fill(self, system: str, prompt: str, schema: Schema) -> dict[str, Any]:
        """Answer as JSON that matches the schema."""
        ...

    def talk(self, system: str, prompt: str) -> AsyncIterator[str]:
        """Answer as text, piece by piece."""
        ...


class Claude:
    def __init__(self, name: str, client: anthropic.AsyncAnthropic) -> None:
        self.name = name
        self._client = client

    async def fill(self, system: str, prompt: str, schema: Schema) -> dict[str, Any]:
        try:
            reply = await self._client.messages.create(
                model=self.name,
                max_tokens=600,
                system=_cached(system),
                messages=[{"role": "user", "content": prompt}],
                thinking={"type": "disabled"},
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except anthropic.APIError as error:
            raise ModelFailed(type(error).__name__) from error
        if reply.stop_reason != "end_turn":
            raise ModelFailed(f"stopped: {reply.stop_reason}")
        return _parse("".join(b.text for b in reply.content if b.type == "text"))

    async def talk(self, system: str, prompt: str) -> AsyncIterator[str]:
        try:
            async with self._client.messages.stream(
                model=self.name,
                max_tokens=200,
                system=_cached(system),
                messages=[{"role": "user", "content": prompt}],
                thinking={"type": "disabled"},
                output_config={"effort": "low"},
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except anthropic.APIError as error:
            raise ModelFailed(type(error).__name__) from error


def _cached(system: str) -> list[anthropic.types.TextBlockParam]:
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


class Gemini:
    def __init__(self, name: str, client: genai.Client) -> None:
        self.name = name
        self._client = client

    async def fill(self, system: str, prompt: str, schema: Schema) -> dict[str, Any]:
        try:
            reply = await self._client.aio.models.generate_content(
                model=self.name,
                contents=prompt,
                config=gemini.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_json_schema=schema,
                    max_output_tokens=600,
                ),
            )
        except Exception as error:  # the SDK raises transport errors of several kinds
            raise ModelFailed(type(error).__name__) from error
        return _parse(reply.text or "")

    async def talk(self, system: str, prompt: str) -> AsyncIterator[str]:
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self.name,
                contents=prompt,
                config=gemini.GenerateContentConfig(
                    system_instruction=system, max_output_tokens=200
                ),
            )
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except Exception as error:
            raise ModelFailed(type(error).__name__) from error


def _parse(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except ValueError as error:
        raise ModelFailed("not JSON") from error
    if not isinstance(value, dict):
        raise ModelFailed("not an object")
    return value


def choose(settings: Settings) -> Model | None:
    """The configured model, or None for written lines only."""
    claude, google = settings.anthropic_api_key, settings.gemini_api_key
    if settings.model in ("auto", "claude") and claude:
        # No retries. A caller is waiting, and written lines are ready.
        client = anthropic.AsyncAnthropic(
            api_key=claude.get_secret_value(), timeout=4.0, max_retries=0
        )
        return Claude(settings.claude_model, client)
    if settings.model in ("auto", "gemini") and google:
        return Gemini(settings.gemini_model, genai.Client(api_key=google.get_secret_value()))
    if settings.model in ("claude", "gemini"):
        raise ValueError(f"MODEL is {settings.model}, but its API key is not set")
    return None
