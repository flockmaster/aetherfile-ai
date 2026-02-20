"""File management service — upload pipeline (parse → metadata → chunk → embed → store)."""

from __future__ import annotations

import re
import uuid

from ..parsers import get_parser
from ..services.llm_service import (
    generate_file_metadata,
    get_text_embedding,
    generate_chunk_summaries,
    generate_document_structure,
)
from ..services.chunker import (
    chunk_markdown_with_tree,
    chunk_plain_text,
    TreeTextChunk,
)
from ..storage.database import (
    insert_file,
    get_files,
    get_file,
    delete_file as db_delete_file,
    insert_chunks,
    get_chunks_by_file,
    save_file_blob,
    get_file_blob,
)
from ..storage.vector_store import (
    ensure_vec_table,
    upsert_vectors,
    delete_vectors_by_file,
)


async def upload_file(
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict:
    """Full upload pipeline: parse → metadata → chunk → embed → store."""
    file_id = str(uuid.uuid4())

    # 1. Parse file → text
    parser = get_parser(filename, mime_type)
    content = await parser.parse(file_bytes, filename, api_key=api_key, base_url=base_url, model=model)

    if not content or len(content) < 5:
        insert_file(
            file_id, filename, _detect_type(filename), len(file_bytes),
            content or "", "未分类/解析失败", "文件内容为空或无法解析。",
        )
        save_file_blob(file_id, file_bytes)
        return {"file_id": file_id, "filename": filename, "chunk_count": 0, "status": "empty"}

    # 2. LLM metadata (category, summary, keywords)
    metadata = await generate_file_metadata(filename, content, api_key=api_key, base_url=base_url, model=model)

    # 3. File-level embedding
    file_embedding = await get_text_embedding(
        f"{filename}\n{metadata['summary']}\n{content[:2000]}",
        api_key=api_key, base_url=base_url, model=model,
    )

    # 4. Chunking
    has_markdown_headings = bool(re.search(r"^#{1,6}\s+.+", content, re.MULTILINE))
    is_markdown = filename.lower().endswith(".md") or has_markdown_headings

    tree_chunks: list[TreeTextChunk] | None = None
    if is_markdown:
        tree_chunks = chunk_markdown_with_tree(content)
    elif len(content) > 3000:
        structured = await generate_document_structure(
            content, api_key=api_key, base_url=base_url, model=model,
        )
        if structured:
            tree_chunks = chunk_markdown_with_tree(structured)

    if tree_chunks is None:
        raw_chunks = chunk_plain_text(content)
        chunk_dicts = [
            {
                "id": f"{file_id}-plain-{i}",
                "heading": c.heading,
                "content": c.content,
                "level": 0,
                "parent_id": None,
                "child_ids": [],
                "embedding": None,
                "summary": "",
            }
            for i, c in enumerate(raw_chunks)
        ]
    else:
        chunk_dicts = [
            {
                "id": c.id,
                "heading": c.heading,
                "content": c.content,
                "level": c.level,
                "parent_id": c.parent_id,
                "child_ids": c.child_ids,
                "embedding": None,
                "summary": "",
            }
            for c in tree_chunks
        ]

    # 5. Chunk embeddings
    for cd in chunk_dicts:
        emb = await get_text_embedding(
            f"{cd['heading']}\n\n{cd['content']}",
            api_key=api_key, base_url=base_url, model=model,
        )
        cd["embedding"] = emb

    # 6. Chunk summaries (batched LLM call)
    if chunk_dicts:
        summaries = await generate_chunk_summaries(
            chunk_dicts, api_key=api_key, base_url=base_url, model=model,
        )
        for cd in chunk_dicts:
            cd["summary"] = summaries.get(cd["id"], "")

    # 7. Persist to SQLite
    insert_file(
        file_id, filename, _detect_type(filename), len(file_bytes),
        content, metadata["category"], metadata["summary"],
        metadata["keywords"], file_embedding,
    )
    if chunk_dicts:
        insert_chunks(file_id, chunk_dicts)

    # 8. Persist vectors (sqlite-vec)
    ensure_vec_table()
    vec_ids = [cd["id"] for cd in chunk_dicts if cd.get("embedding")]
    vec_embs = [cd["embedding"] for cd in chunk_dicts if cd.get("embedding")]
    if vec_ids:
        upsert_vectors(vec_ids, vec_embs)

    # 9. Save raw file blob
    save_file_blob(file_id, file_bytes)

    return {
        "file_id": file_id,
        "filename": filename,
        "chunk_count": len(chunk_dicts),
        "category": metadata["category"],
        "summary": metadata["summary"],
        "keywords": metadata["keywords"],
        "status": "ok",
    }


def list_files() -> list[dict]:
    """Return all files (without full content)."""
    return get_files()


def get_file_detail(file_id: str) -> dict | None:
    """Return file detail with chunks."""
    f = get_file(file_id)
    if not f:
        return None
    f["chunks"] = get_chunks_by_file(file_id)
    return f


def remove_file(file_id: str) -> bool:
    """Delete file + chunks + vectors + blob."""
    delete_vectors_by_file(file_id)
    return db_delete_file(file_id)


def get_raw_file(file_id: str) -> bytes | None:
    """Get original file bytes."""
    return get_file_blob(file_id)


def _detect_type(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return "pdf"
    if lower.endswith(".docx"):
        return "docx"
    return "text"
