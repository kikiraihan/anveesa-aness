"""Markdown parser — converts .md files into structured sections."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ParsedSection:
    source_file: str
    section_path: str
    heading_level: int
    content: str
    is_code_block: bool = False
    is_table: bool = False
    metadata: dict = field(default_factory=dict)


def parse_markdown(file_path: str | Path, source_label: str | None = None) -> list[ParsedSection]:
    """
    Parse a Markdown file into structured sections.

    Preserves heading hierarchy, keeps code blocks and tables intact.
    Returns a flat list of ParsedSection objects ordered as they appear.
    """
    path = Path(file_path)
    source = source_label or str(path)
    text = path.read_text(encoding="utf-8")
    return parse_markdown_text(text, source)


def parse_markdown_text(text: str, source: str = "") -> list[ParsedSection]:
    """Parse raw Markdown text into structured sections."""
    lines = text.splitlines(keepends=True)
    sections: list[ParsedSection] = []

    heading_stack: list[tuple[int, str]] = []  # (level, title)
    current_lines: list[str] = []
    current_level = 0
    in_code_block = False
    code_fence = ""

    def _section_path() -> str:
        return " > ".join(title for _, title in heading_stack)

    def _flush(level: int = 0) -> None:
        nonlocal current_lines, current_level
        content = "".join(current_lines).strip()
        if content:
            sections.append(
                ParsedSection(
                    source_file=source,
                    section_path=_section_path(),
                    heading_level=current_level,
                    content=content,
                )
            )
        current_lines = []
        current_level = level

    i = 0
    while i < len(lines):
        line = lines[i]

        # Track fenced code blocks (``` or ~~~)
        fence_match = re.match(r"^(`{3,}|~{3,})", line)
        if fence_match:
            if not in_code_block:
                in_code_block = True
                code_fence = fence_match.group(1)[0]
                # Start collecting code block — flush any preceding prose first
                prose = "".join(current_lines).strip()
                if prose:
                    sections.append(
                        ParsedSection(
                            source_file=source,
                            section_path=_section_path(),
                            heading_level=current_level,
                            content=prose,
                        )
                    )
                current_lines = [line]
            elif line.strip().startswith(code_fence):
                in_code_block = False
                current_lines.append(line)
                code_content = "".join(current_lines).strip()
                sections.append(
                    ParsedSection(
                        source_file=source,
                        section_path=_section_path(),
                        heading_level=current_level,
                        content=code_content,
                        is_code_block=True,
                    )
                )
                current_lines = []
            else:
                current_lines.append(line)
            i += 1
            continue

        if in_code_block:
            current_lines.append(line)
            i += 1
            continue

        # Detect ATX headings (# ## ### etc.)
        heading_match = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            _flush(level)
            # Update heading stack
            heading_stack = [(l, t) for l, t in heading_stack if l < level]
            heading_stack.append((level, title))
            i += 1
            continue

        # Detect Markdown tables (lines starting with |)
        if line.strip().startswith("|"):
            _flush(current_level)
            table_lines = [line]
            i += 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            table_content = "".join(table_lines).strip()
            sections.append(
                ParsedSection(
                    source_file=source,
                    section_path=_section_path(),
                    heading_level=current_level,
                    content=table_content,
                    is_table=True,
                )
            )
            continue

        current_lines.append(line)
        i += 1

    _flush()
    return sections
