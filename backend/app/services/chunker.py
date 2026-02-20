"""Tree-aware Markdown document chunker.

Ported from utils/textChunker.ts — splits documents into semantically
meaningful chunks with heading-path context and parent-child tree structure.

Strategy:
  1. Split by heading hierarchy (##, ###, etc.)
  2. Each chunk preserves its heading context path
  3. Oversized chunks get split by paragraphs, then sentences
  4. Tiny chunks get merged with neighbors
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from ..config import MIN_CHUNK_LENGTH, MAX_CHUNK_LENGTH, IDEAL_CHUNK_LENGTH


@dataclass
class TextChunk:
    heading: str  # heading path, e.g. "登录 > 业务规则 > 密码安全策略"
    content: str


@dataclass
class TreeTextChunk:
    id: str
    heading: str
    content: str
    level: int  # 0=root, 1=h1, 2=h2 ...
    parent_id: str | None
    child_ids: list[str] = field(default_factory=list)


# =====================================================================
# Internal splitting helpers
# =====================================================================

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")


def _split_by_sentences(text: str, heading: str) -> list[TextChunk]:
    """Split by Chinese/English sentence endings as a recursive fallback."""
    sentences = re.split(r"(?<=[。？！.?!])\s*", text)
    result: list[TextChunk] = []
    buffer = ""
    part_index = 1

    for sentence in sentences:
        trimmed = sentence.strip()
        if not trimmed:
            continue
        if len(buffer) + len(trimmed) > IDEAL_CHUNK_LENGTH and buffer:
            result.append(TextChunk(
                heading=f"{heading} (第{part_index}部分)",
                content=buffer.strip(),
            ))
            buffer = trimmed
            part_index += 1
        else:
            buffer += (" " if buffer else "") + trimmed

    if buffer.strip():
        result.append(TextChunk(
            heading=f"{heading} (第{part_index}部分)" if part_index > 1 else heading,
            content=buffer.strip(),
        ))

    # Last resort: hard-split anything still over MAX_CHUNK_LENGTH
    final: list[TextChunk] = []
    for chunk in result:
        if len(chunk.content) <= MAX_CHUNK_LENGTH:
            final.append(chunk)
        else:
            offset = 0
            hard_part = part_index
            while offset < len(chunk.content):
                final.append(TextChunk(
                    heading=f"{chunk.heading} (第{hard_part}部分)",
                    content=chunk.content[offset : offset + IDEAL_CHUNK_LENGTH],
                ))
                offset += IDEAL_CHUNK_LENGTH
                hard_part += 1

    return final if final else [TextChunk(heading=heading, content=text)]


def _split_long_content(content: str, heading: str) -> list[TextChunk]:
    """Split a long block by paragraphs, with sentence-level fallback."""
    paragraphs = re.split(r"\n{2,}", content)
    result: list[TextChunk] = []
    buffer = ""
    part_index = 1

    for para in paragraphs:
        trimmed = para.strip()
        if not trimmed:
            continue
        if len(buffer) + len(trimmed) > IDEAL_CHUNK_LENGTH and buffer:
            result.append(TextChunk(
                heading=f"{heading} (第{part_index}部分)",
                content=buffer.strip(),
            ))
            buffer = trimmed
            part_index += 1
        else:
            buffer += ("\n\n" if buffer else "") + trimmed

    if buffer.strip():
        result.append(TextChunk(
            heading=f"{heading} (第{part_index}部分)" if part_index > 1 else heading,
            content=buffer.strip(),
        ))

    # Recursively split any chunks still over MAX_CHUNK_LENGTH
    final: list[TextChunk] = []
    for chunk in result:
        if len(chunk.content) > MAX_CHUNK_LENGTH:
            final.extend(_split_by_sentences(chunk.content, chunk.heading))
        else:
            final.append(chunk)
    return final


# =====================================================================
# Flat Markdown chunker (without tree)
# =====================================================================


def chunk_markdown(markdown: str) -> list[TextChunk]:
    """Split Markdown into heading-based chunks (flat, no tree metadata)."""
    if not markdown or not markdown.strip():
        return []

    lines = markdown.split("\n")
    raw_sections: list[dict] = []
    current: dict = {"level": 0, "title": "文档概述", "lines": []}

    for line in lines:
        m = _HEADING_RE.match(line)
        if m:
            if current["lines"] or not raw_sections:
                raw_sections.append(dict(current))
            current = {"level": len(m.group(1)), "title": m.group(2).strip(), "lines": []}
        else:
            current["lines"].append(line)

    if current["lines"]:
        raw_sections.append(current)

    # Build heading path context
    heading_stack: list[str] = []
    chunks: list[TextChunk] = []

    for section in raw_sections:
        content = "\n".join(section["lines"]).strip()
        if not content:
            continue

        level = section["level"]
        if level > 0:
            while len(heading_stack) >= level:
                heading_stack.pop()
            heading_stack.append(section["title"])

        heading_path = " > ".join(heading_stack) if heading_stack else section["title"]

        if len(content) > MAX_CHUNK_LENGTH:
            chunks.extend(_split_long_content(content, heading_path))
        else:
            chunks.append(TextChunk(heading=heading_path, content=content))

    return _merge_small_chunks(chunks)


def _merge_small_chunks(chunks: list[TextChunk]) -> list[TextChunk]:
    """Merge chunks shorter than MIN_CHUNK_LENGTH with their next neighbor."""
    if len(chunks) <= 1:
        return chunks

    result: list[TextChunk] = []
    i = 0
    while i < len(chunks):
        current = chunks[i]
        if len(current.content) < MIN_CHUNK_LENGTH and i + 1 < len(chunks):
            nxt = chunks[i + 1]
            result.append(TextChunk(
                heading=f"{current.heading} + {nxt.heading}",
                content=f"{current.content}\n\n{nxt.content}",
            ))
            i += 2
        else:
            result.append(current)
            i += 1
    return result


# =====================================================================
# Tree-aware Markdown chunker
# =====================================================================


def chunk_markdown_with_tree(markdown: str) -> list[TreeTextChunk]:
    """Split Markdown into heading-based chunks with parent-child tree structure."""
    if not markdown or not markdown.strip():
        return []

    lines = markdown.split("\n")
    raw_sections: list[dict] = []
    current: dict = {"level": 0, "title": "文档概述", "lines": []}

    for line in lines:
        m = _HEADING_RE.match(line)
        if m:
            if current["lines"] or not raw_sections:
                raw_sections.append(dict(current))
            current = {"level": len(m.group(1)), "title": m.group(2).strip(), "lines": []}
        else:
            current["lines"].append(line)

    if current["lines"]:
        raw_sections.append(current)

    # Build tree with parent-child relationships
    base_id = f"tc-{int(time.time() * 1000)}"
    all_nodes: list[TreeTextChunk] = []
    ancestor_stack: list[TreeTextChunk] = []

    for idx, section in enumerate(raw_sections):
        content = "\n".join(section["lines"]).strip()
        if not content:
            continue

        node_id = f"{base_id}-{idx}"
        level = section["level"]

        # Pop ancestors at same or deeper level
        while ancestor_stack and ancestor_stack[-1].level >= level:
            ancestor_stack.pop()

        parent = ancestor_stack[-1] if ancestor_stack else None

        # Build heading path from ancestor stack
        path_parts = [a.heading.split(" > ")[-1] for a in ancestor_stack]
        if level > 0:
            path_parts.append(section["title"])
        heading_path = " > ".join(path_parts) if path_parts else section["title"]

        node = TreeTextChunk(
            id=node_id,
            heading=heading_path,
            content=content,
            level=level,
            parent_id=parent.id if parent else None,
            child_ids=[],
        )

        if parent:
            parent.child_ids.append(node_id)

        if level > 0:
            ancestor_stack.append(node)

        all_nodes.append(node)

    # Split oversized chunks — sub-chunks inherit tree metadata
    result: list[TreeTextChunk] = []
    for node in all_nodes:
        if len(node.content) > MAX_CHUNK_LENGTH:
            sub_chunks = _split_long_content(node.content, node.heading)
            for i, sub in enumerate(sub_chunks):
                result.append(TreeTextChunk(
                    id=node.id if i == 0 else f"{node.id}-p{i + 1}",
                    heading=sub.heading,
                    content=sub.content,
                    level=node.level,
                    parent_id=node.parent_id if i == 0 else node.id,
                    child_ids=list(node.child_ids) if i == 0 else [],
                ))
        else:
            result.append(node)

    return _merge_small_tree_chunks(result)


def _merge_small_tree_chunks(chunks: list[TreeTextChunk]) -> list[TreeTextChunk]:
    """Merge tiny tree chunks with neighbors, patching parent_id references."""
    if len(chunks) <= 1:
        return chunks

    result: list[TreeTextChunk] = []
    id_remap: dict[str, str] = {}  # absorbed_id -> survivor_id
    i = 0

    while i < len(chunks):
        current = chunks[i]
        if len(current.content) < MIN_CHUNK_LENGTH and i + 1 < len(chunks):
            nxt = chunks[i + 1]
            merged_id = current.id
            id_remap[nxt.id] = merged_id
            result.append(TreeTextChunk(
                id=merged_id,
                heading=f"{current.heading} + {nxt.heading}",
                content=f"{current.content}\n\n{nxt.content}",
                level=min(current.level, nxt.level),
                parent_id=current.parent_id,
                child_ids=current.child_ids + nxt.child_ids,
            ))
            i += 2
        else:
            result.append(current)
            i += 1

    # Patch broken parent_id references
    if id_remap:
        for chunk in result:
            if chunk.parent_id and chunk.parent_id in id_remap:
                chunk.parent_id = id_remap[chunk.parent_id]

    return result


# =====================================================================
# Plain text chunker
# =====================================================================


def chunk_plain_text(text: str) -> list[TextChunk]:
    """Chunk plain text (non-markdown) by paragraph boundaries."""
    if not text or not text.strip():
        return []
    if len(text) <= MAX_CHUNK_LENGTH:
        return [TextChunk(heading="全文", content=text.strip())]
    return _split_long_content(text, "文档内容")


# =====================================================================
# Smart dispatcher
# =====================================================================


def chunk_document(content: str, is_markdown: bool = False) -> list[TextChunk]:
    """Auto-detect format and chunk accordingly."""
    if not content or not content.strip():
        return []

    has_markdown_headings = bool(re.search(r"^#{1,6}\s+.+", content, re.MULTILINE))

    if is_markdown or has_markdown_headings:
        return chunk_markdown(content)

    return chunk_plain_text(content)
