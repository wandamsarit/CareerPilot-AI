from __future__ import annotations

import json
from typing import Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)

# Must match the Vector(1536) columns in the database schema
EMBEDDING_DIM = 1536


class GeminiClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.gemini_model
        self.embedding_model = settings.gemini_embedding_model
        self._api_key = (settings.gemini_api_key or "").strip()
        self._client = (
            genai.Client(api_key=self._api_key) if self._api_key else None
        )

    @property
    def available(self) -> bool:
        return bool(self._api_key and self._client is not None)

    async def chat(
        self,
        *,
        system: str,
        user: str,
        temperature: float = 0.2,
    ) -> str:
        if not self.available or self._client is None:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        response = await self._client.aio.models.generate_content(
            model=self.model,
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
            ),
        )
        return (response.text or "").strip()

    async def structured(
        self,
        *,
        system: str,
        user: str,
        response_model: Type[T],
        temperature: float = 0.1,
    ) -> T:
        if not self.available or self._client is None:
            raise RuntimeError("GEMINI_API_KEY is not configured")
        schema = response_model.model_json_schema()
        response = await self._client.aio.models.generate_content(
            model=self.model,
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Failed to parse structured Gemini response")
        return response_model.model_validate(json.loads(text))

    async def embed(self, text: str) -> list[float]:
        if not self.available or self._client is None:
            return [0.0] * EMBEDDING_DIM
        response = await self._client.aio.models.embed_content(
            model=self.embedding_model,
            contents=text[:8000],
            config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
        )
        values: list[float] = []
        if response.embeddings:
            values = list(response.embeddings[0].values or [])
        if len(values) < EMBEDDING_DIM:
            values = values + [0.0] * (EMBEDDING_DIM - len(values))
        return values[:EMBEDDING_DIM]


# Backward-compatible alias used by existing imports
OpenAIClient = GeminiClient
