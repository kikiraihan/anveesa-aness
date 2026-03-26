from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EmbeddingConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    provider: Literal["ollama", "openai", "google", "huggingface"] = "openai"
    model: str = "text-embedding-3-small"
    base_url: str = "http://localhost:11434"
    dimensions: int = 1536


class TierConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    provider: str = "openrouter"   # openrouter | anthropic | openai | google | ollama
    model: str = "google/gemma-3-12b-it:free"
    max_tokens: int = 1024
    base_url: str | None = None


class GenerationConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    tier1: TierConfig = Field(default_factory=TierConfig)
    tier2: TierConfig = Field(
        default_factory=lambda: TierConfig(
            provider="google",
            model="gemini/gemini-2.0-flash",
            max_tokens=2048,
        )
    )
    tier3: TierConfig = Field(
        default_factory=lambda: TierConfig(
            provider="anthropic",
            model="claude-sonnet-4-6",
            max_tokens=4096,
        )
    )


class RetrievalConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    top_k: int = 5
    min_similarity: float = 0.65
    rerank: bool = False


class ChunkingConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    max_tokens: int = 512
    overlap_tokens: int = 64


class DatabaseConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    url: str = "postgresql+asyncpg://aness:aness@localhost:5432/aness"


class RedisConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    url: str = "redis://localhost:6379"


class CogneeConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    enabled: bool = True
    graph_store: str = "kuzu"
    vector_store: str = "lancedb"
    metadata_store: str = "sqlite"
    graph_data_path: str = "./.cognee_data"
    search_mode: str = "GRAPH_COMPLETION"
    session_history_limit: int = 10
    use_graph_for_tier: int = 2


class RouterConfig(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    simple_token_threshold: int = 15
    complex_token_threshold: int = 50
    high_similarity_threshold: float = 0.88
    low_similarity_threshold: float = 0.72


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://aness:aness@localhost:5432/aness"
    redis_url: str = "redis://localhost:6379"

    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    cognee: CogneeConfig = Field(default_factory=CogneeConfig)
    router: RouterConfig = Field(default_factory=RouterConfig)

    @classmethod
    def from_yaml(cls, path: str | Path = "config.yaml") -> "Settings":
        path = Path(path)
        if not path.exists():
            return cls()
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        # Flatten nested db/redis keys so env overrides still work
        if "database" in data:
            data["database_url"] = data.pop("database", {}).get("url", data.get("database_url"))
        if "redis" in data:
            data["redis_url"] = data.pop("redis", {}).get("url", data.get("redis_url"))
        return cls(**data)


@lru_cache
def get_settings() -> Settings:
    return Settings.from_yaml()
