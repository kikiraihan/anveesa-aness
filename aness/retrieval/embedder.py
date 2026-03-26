"""Provider-agnostic embedding adapter."""
from __future__ import annotations

import httpx

from aness.config import Settings


class BaseEmbedder:
    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed(t) for t in texts]


class OllamaEmbedder(BaseEmbedder):
    def __init__(self, model: str, base_url: str) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")

    async def embed(self, text: str) -> list[float]:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": text},
            )
            resp.raise_for_status()
            return resp.json()["embedding"]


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


class HuggingFaceEmbedder(BaseEmbedder):
    def __init__(self, model: str) -> None:
        self.model = model
        self._pipeline = None

    def _get_pipeline(self):
        if self._pipeline is None:
            from sentence_transformers import SentenceTransformer  # type: ignore
            self._pipeline = SentenceTransformer(self.model)
        return self._pipeline

    async def embed(self, text: str) -> list[float]:
        return self._get_pipeline().encode(text).tolist()

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return self._get_pipeline().encode(texts).tolist()


def get_embedder(settings: Settings) -> BaseEmbedder:
    cfg = settings.embedding
    if cfg.provider == "ollama":
        return OllamaEmbedder(model=cfg.model, base_url=cfg.base_url)
    elif cfg.provider == "openai":
        return OpenAIEmbedder(model=cfg.model)
    elif cfg.provider == "google":
        return GoogleEmbedder(model=cfg.model)
    elif cfg.provider == "huggingface":
        return HuggingFaceEmbedder(model=cfg.model)
    else:
        raise ValueError(f"Unknown embedding provider: {cfg.provider}")
