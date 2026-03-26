"""Semantic chunker — splits ParsedSections into token-bounded chunks with overlap."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

import tiktoken

from aness.ingestion.parser import ParsedSection

_enc = None


def _get_encoder() -> tiktoken.Encoding:
    global _enc
    if _enc is None:
        _enc = tiktoken.get_encoding("cl100k_base")
    return _enc


def _token_count(text: str) -> int:
    return len(_get_encoder().encode(text))


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Chunk:
    source_file: str
    section_path: str
    heading_level: int
    content: str
    token_count: int
    content_hash: str
    chunk_index: int
    is_code_block: bool = False
    is_table: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


def chunk_sections(
    sections: list[ParsedSection],
    max_tokens: int = 512,
    overlap_tokens: int = 64,
) -> list[Chunk]:
    """
    Convert ParsedSections into token-bounded Chunk objects.

    - Code blocks and tables are always kept as a single chunk (never split).
    - Regular prose sections that exceed max_tokens are split with overlap.
    """
    chunks: list[Chunk] = []
    chunk_index = 0

    for section in sections:
        # Code blocks and tables: keep intact regardless of size
        if section.is_code_block or section.is_table:
            chunks.append(
                Chunk(
                    source_file=section.source_file,
                    section_path=section.section_path,
                    heading_level=section.heading_level,
                    content=section.content,
                    token_count=_token_count(section.content),
                    content_hash=_content_hash(section.content),
                    chunk_index=chunk_index,
                    is_code_block=section.is_code_block,
                    is_table=section.is_table,
                )
            )
            chunk_index += 1
            continue

        tokens = _get_encoder().encode(section.content)
        if len(tokens) <= max_tokens:
            chunks.append(
                Chunk(
                    source_file=section.source_file,
                    section_path=section.section_path,
                    heading_level=section.heading_level,
                    content=section.content,
                    token_count=len(tokens),
                    content_hash=_content_hash(section.content),
                    chunk_index=chunk_index,
                )
            )
            chunk_index += 1
        else:
            # Sliding window split with overlap
            start = 0
            while start < len(tokens):
                end = min(start + max_tokens, len(tokens))
                window_tokens = tokens[start:end]
                window_text = _get_encoder().decode(window_tokens)
                chunks.append(
                    Chunk(
                        source_file=section.source_file,
                        section_path=section.section_path,
                        heading_level=section.heading_level,
                        content=window_text,
                        token_count=len(window_tokens),
                        content_hash=_content_hash(window_text),
                        chunk_index=chunk_index,
                    )
                )
                chunk_index += 1
                if end == len(tokens):
                    break
                start = end - overlap_tokens  # slide back by overlap

    return chunks
