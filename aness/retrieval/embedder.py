"""Provider-agnostic embedding adapter."""
from __future__ import annotations

import asyncio
from functools import lru_cache

from aness.config import Settings


class BaseEmbedder:
    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed(t) for t in texts]


class OpenAIEmbedder(BaseEmbedder):
    def __init__(self, model: str) -> None:
        self.model = model

    async def embed(self, text: str) -> list[float]:
        import openai  # type: ignore
        client = openai.AsyncOpenAI()
        resp = await client.embeddings.create(model=self.model, input=text)
        return resp.data[0].embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        import openai  # type: ignore
        client = openai.AsyncOpenAI()
        resp = await client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in sorted(resp.data, key=lambda x: x.index)]


class GoogleEmbedder(BaseEmbedder):
    def __init__(self, model: str) -> None:
        self.model = model

    async def embed(self, text: str) -> list[float]:
        import google.generativeai as genai  # type: ignore
        result = genai.embed_content(model=self.model, content=text)
        return result["embedding"]


@lru_cache(maxsize=1)
def _get_st_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_name)


class HuggingFaceEmbedder(BaseEmbedder):
    """Local embedding via sentence-transformers. No API key required."""

    def __init__(self, model: str) -> None:
        self.model = model

    async def embed(self, text: str) -> list[float]:
        st = await asyncio.to_thread(_get_st_model, self.model)
        vector = await asyncio.to_thread(st.encode, text)
        return vector.tolist()

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        st = await asyncio.to_thread(_get_st_model, self.model)
        vectors = await asyncio.to_thread(st.encode, texts)
        return [v.tolist() for v in vectors]


def get_embedder(settings: Settings) -> BaseEmbedder:
    cfg = settings.embedding
    if cfg.provider == "openai":
        return OpenAIEmbedder(model=cfg.model)
    elif cfg.provider == "google":
        return GoogleEmbedder(model=cfg.model)
    elif cfg.provider == "huggingface":
        return HuggingFaceEmbedder(model=cfg.model)
    else:
        raise ValueError(f"Unknown embedding provider: {cfg.provider}")
