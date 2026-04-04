"""Provider-agnostic embedding adapter (cloud providers only)."""
from __future__ import annotations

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


def get_embedder(settings: Settings) -> BaseEmbedder:
    cfg = settings.embedding
    if cfg.provider == "openai":
        return OpenAIEmbedder(model=cfg.model)
    elif cfg.provider == "google":
        return GoogleEmbedder(model=cfg.model)
    else:
        raise ValueError(f"Unknown embedding provider: {cfg.provider}")
