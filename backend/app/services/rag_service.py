"""RAG retrieval + Chat service — two-stage chunk search with tree-aware context.

Ported from services/geminiService.ts chatWithRepository().
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from ..config import VECTOR_WEIGHT, KEYWORD_THRESHOLD
from ..services.llm_service import call_llm, get_text_embedding
from ..storage.database import get_files, get_file, get_chunks_by_file, get_all_chunks
from ..storage.vector_store import search_vectors, ensure_vec_table


# =====================================================================
# Text utilities
# =====================================================================


def tokenize_for_search(text: str) -> list[str]:
    """Chinese-aware tokenizer: bigrams for CJK, whitespace tokens for others."""
    cleaned = text.lower()
    cleaned = re.sub(
        r"[，。？！、；：\u201c\u201d\u2018\u2019（）【】《》…—?!.,;:\"'()\[\]<>{}/\\~`@#$%^&*+=|]",
        " ", cleaned,
    ).strip()
    if not cleaned:
        return []

    parts = cleaned.split()
    tokens: list[str] = []

    for part in parts:
        has_chinese = bool(re.search(r"[\u4e00-\u9fff]", part))
        if has_chinese and len(part) >= 2:
            for i in range(len(part) - 1):
                bigram = part[i : i + 2]
                if re.search(r"[\u4e00-\u9fff]", bigram):
                    tokens.append(bigram)
            if len(part) <= 4:
                tokens.append(part)
        elif len(part) >= 2:
            tokens.append(part)

    return list(dict.fromkeys(tokens))  # dedup preserving order


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _extract_relevant_snippet(content: str, query: str, max_len: int = 800) -> str:
    text = re.sub(r"\s+", " ", content or "").strip()
    if not text:
        return ""
    if len(text) <= max_len:
        return text

    query_terms = tokenize_for_search(query)
    best_idx = -1
    for term in query_terms:
        idx = text.lower().find(term)
        if idx >= 0:
            best_idx = idx
            break

    if best_idx < 0:
        return text[:max_len] + "..."

    half = max_len // 2
    start = max(0, best_idx - half)
    end = min(len(text), start + max_len)
    return ("..." if start > 0 else "") + text[start:end] + ("..." if end < len(text) else "")


# =====================================================================
# LLM tree search fallback
# =====================================================================


async def _tree_search_chunks(
    query: str,
    chunks: list[dict[str, Any]],
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> list[str]:
    """Use LLM to navigate document tree and find relevant chunk indices."""
    if not chunks:
        return []

    index_text = "\n".join(
        f"[{i}] {c['heading']}" + (f" — {c['summary']}" if c.get("summary") else "")
        for i, c in enumerate(chunks)
    )

    prompt = (
        f"以下是一份文档的章节目录（含摘要）：\n\n{index_text}\n\n"
        f"用户问题：「{query}」\n\n"
        "请仔细分析问题，找出最可能包含答案的章节编号。"
        "返回编号的 JSON 数组（最多 5 个），例如 [0, 3, 7]。只返回 JSON 数组，不要任何其他内容。"
    )

    try:
        raw = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model)
        if not raw:
            return []
        json_match = re.search(r"\[[\s\S]*\]", raw)
        if not json_match:
            return []
        indices = json.loads(json_match.group(0))
        if not isinstance(indices, list):
            return []
        return [
            chunks[i]["id"]
            for i in indices
            if isinstance(i, int) and 0 <= i < len(chunks)
        ]
    except Exception:
        return []


# =====================================================================
# Core RAG chat
# =====================================================================


async def chat(
    query: str,
    *,
    file_ids: list[str] | None = None,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict:
    """Full RAG chat: retrieve → rank → context build → LLM answer."""
    if not query.strip():
        return {"answer": "请输入问题。", "sources": []}

    query_terms = tokenize_for_search(query)
    query_embedding = await get_text_embedding(query, api_key=api_key, base_url=base_url, model=model)

    # Load files (optionally filtered)
    all_files = get_files()
    if file_ids:
        all_files = [f for f in all_files if f["id"] in file_ids]

    if not all_files:
        return {"answer": "知识库中暂无文件，请先上传文档。", "sources": []}

    # ---- 1. Score files globally ----
    file_base_scores: dict[str, float] = {}

    for f in all_files:
        score = 0.0
        name_lower = f["name"].lower()
        summary_lower = (f.get("summary") or "").lower()

        for term in query_terms:
            if term in name_lower:
                score += 0.15
                break
        for term in query_terms:
            if term in summary_lower:
                score += 0.1
                break
        keywords = f.get("keywords") or []
        if any(
            any(term in kw.lower() or kw.lower() in term for term in query_terms)
            for kw in keywords
        ):
            score += 0.1

        vec_score = 0.0
        if query_embedding and f.get("embedding"):
            vec_score = cosine_similarity(query_embedding, f["embedding"])

        file_base_scores[f["id"]] = score + vec_score * VECTOR_WEIGHT

    # ---- 2. Two-stage chunk scoring ----
    all_candidates: list[dict[str, Any]] = []

    # Add file-summary candidates
    for f in all_files:
        all_candidates.append({
            "file": f,
            "score": file_base_scores.get(f["id"], 0),
            "snippet": f.get("summary") or (f.get("content") or "")[:500],
            "source_type": "file-summary",
            "heading": None,
            "chunk_id": None,
        })

    for f in all_files:
        chunks = get_chunks_by_file(f["id"])
        if not chunks:
            continue

        # Stage 1: lightweight scan
        stage1: list[tuple[dict, float]] = []
        for chunk in chunks:
            s1_score = 0.0
            emb = chunk.get("embedding")
            if emb and query_embedding:
                s1_score += cosine_similarity(query_embedding, emb) * VECTOR_WEIGHT

            heading_lower = chunk["heading"].lower()
            summary_lower = (chunk.get("summary") or "").lower()
            for term in query_terms:
                if term in heading_lower:
                    s1_score += 0.15
                if term in summary_lower:
                    s1_score += 0.10

            if s1_score > 0.15:
                stage1.append((chunk, s1_score))

        # Stage 2: deep scoring on top 15
        stage1.sort(key=lambda x: x[1], reverse=True)
        for chunk, s1_score in stage1[:15]:
            content_lower = chunk["content"].lower()
            deep_score = 0.0
            matched = 0
            for term in query_terms:
                if term in content_lower:
                    deep_score += 0.1
                    matched += 1

            if matched > 0:
                deep_score += (matched / max(len(query_terms), 1)) * 0.5

            final = (s1_score * 1.5) + deep_score + (file_base_scores.get(f["id"], 0) * 0.5)

            if s1_score > 0.25 or deep_score > 0.1:
                all_candidates.append({
                    "file": f,
                    "score": final,
                    "snippet": chunk["content"],
                    "source_type": "chunk",
                    "heading": chunk["heading"],
                    "chunk_id": chunk["id"],
                })

    # Sort candidates
    all_candidates.sort(key=lambda c: c["score"], reverse=True)
    sorted_candidates = [c for c in all_candidates if c["score"] > KEYWORD_THRESHOLD]

    # ---- 3. Fallback: paragraph keyword scan ----
    has_chunk_results = any(c["source_type"] == "chunk" for c in sorted_candidates)
    if not has_chunk_results:
        for f in all_files:
            content = f.get("content") or ""
            if len(content) < 50:
                continue
            for seg in re.split(r"\n{2,}", content):
                seg = seg.strip()
                if len(seg) < 20:
                    continue
                seg_lower = seg.lower()
                match_count = sum(1 for term in query_terms if term in seg_lower)
                if match_count >= 2:
                    fb_score = (match_count / max(len(query_terms), 1)) * 0.8 + 0.1
                    sorted_candidates.append({
                        "file": f,
                        "score": fb_score,
                        "snippet": seg[:1500],
                        "source_type": "chunk",
                        "heading": "全文关键词命中",
                        "chunk_id": None,
                    })
        sorted_candidates.sort(key=lambda c: c["score"], reverse=True)

    # ---- 4. LLM tree search fallback for low-confidence ----
    max_chunk_score = max(
        (c["score"] for c in sorted_candidates if c["source_type"] == "chunk"),
        default=0,
    )
    if max_chunk_score < 0.4:
        files_with_chunks = sorted(
            [f for f in all_files],
            key=lambda f: file_base_scores.get(f["id"], 0),
            reverse=True,
        )[:3]
        for f in files_with_chunks:
            chunks = get_chunks_by_file(f["id"])
            if not chunks:
                continue
            chunk_ids = await _tree_search_chunks(
                query, chunks,
                api_key=api_key, base_url=base_url, model=model,
            )
            for cid in chunk_ids:
                chunk = next((c for c in chunks if c["id"] == cid), None)
                if chunk:
                    sorted_candidates.append({
                        "file": f,
                        "score": 0.6,
                        "snippet": chunk["content"],
                        "source_type": "chunk",
                        "heading": chunk["heading"],
                        "chunk_id": chunk["id"],
                    })
        sorted_candidates.sort(key=lambda c: c["score"], reverse=True)

    # ---- 5. Select top context items ----
    used_file_ids: set[str] = set()
    context_items: list[dict] = []

    # Include specified file_ids first
    if file_ids:
        for fid in file_ids:
            sel_chunks = [c for c in sorted_candidates if c["file"]["id"] == fid]
            if sel_chunks:
                context_items.extend(sel_chunks[:3])
            else:
                f = get_file(fid)
                if f:
                    context_items.append({
                        "file": f,
                        "score": 1,
                        "snippet": _extract_relevant_snippet(f.get("content", ""), query, 1500),
                        "source_type": "file-summary",
                        "heading": None,
                        "chunk_id": None,
                    })
            used_file_ids.add(fid)

    for c in sorted_candidates:
        if len(context_items) >= 5:
            break
        fid = c["file"]["id"]
        if fid in used_file_ids and file_ids and fid in file_ids:
            continue
        context_items.append(c)
        used_file_ids.add(fid)

    # ---- 6. Tree-aware context expansion (inject parent chunks) ----
    included_chunk_ids = {c["chunk_id"] for c in context_items if c.get("chunk_id")}
    parent_items: list[dict] = []

    for item in context_items:
        if item["source_type"] != "chunk" or not item.get("chunk_id"):
            continue
        chunks = get_chunks_by_file(item["file"]["id"])
        matched = next((c for c in chunks if c["id"] == item["chunk_id"]), None)
        if not matched or not matched.get("parent_id"):
            continue
        if matched["parent_id"] in included_chunk_ids:
            continue
        parent = next((c for c in chunks if c["id"] == matched["parent_id"]), None)
        if not parent:
            continue
        included_chunk_ids.add(parent["id"])
        parent_items.append({
            "file": item["file"],
            "score": item["score"] * 0.3,
            "snippet": parent.get("summary") or parent["content"][:500],
            "source_type": "chunk",
            "heading": f"[上级章节] {parent['heading']}",
            "chunk_id": parent["id"],
        })

    final_items = (context_items + parent_items)[:7]

    # ---- 7. Build prompt and call LLM ----
    if final_items:
        context_block = "\n\n---\n\n".join(
            _format_context_item(item) for item in final_items
        )
    else:
        context_block = "未找到与问题直接相关的详细内容。"

    unique_file_ids = list(used_file_ids)

    prompt = (
        "你是 AetherFile，一个 AI 桌面助手。\n"
        f"用户问题: \"{query}\"\n\n"
        "请根据以下检索到的文件信息回答用户问题。\n"
        "特别注意文档中的具体数值、规则和条框。\n"
        "如果文件中没有答案，请直接说明。\n\n"
        f"相关文档上下文：\n{context_block}"
    )

    answer = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model)
    if not answer:
        answer = "无法生成回复，请检查 API 配置。"

    return {
        "answer": answer,
        "sources": unique_file_ids,
    }


def _format_context_item(item: dict) -> str:
    parts = [f"[文件: {item['file']['name']}]"]
    heading = item.get("heading")
    if heading and heading.startswith("[上级章节]"):
        parts.append(heading)
        parts.append("（以下为该章节的概要上下文）")
    elif heading:
        parts.append(f"章节: {heading}")
    else:
        parts.append(f"分类: {item['file'].get('category', '')}")
    parts.append(f"内容片段:\n{item['snippet']}")
    return "\n".join(parts)


# =====================================================================
# Simple search (no LLM generation)
# =====================================================================


async def search(
    query: str,
    *,
    top_k: int = 10,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> list[dict]:
    """Search chunks by query. Returns ranked results without LLM answer."""
    if not query.strip():
        return []

    query_terms = tokenize_for_search(query)
    query_embedding = await get_text_embedding(query, api_key=api_key, base_url=base_url, model=model)

    results: list[dict] = []

    # Vector search via sqlite-vec
    if query_embedding:
        try:
            ensure_vec_table()
            vec_results = search_vectors(query_embedding, top_k=top_k * 2)
            for chunk_id, distance in vec_results:
                results.append({
                    "chunk_id": chunk_id,
                    "vector_distance": distance,
                    "keyword_score": 0.0,
                })
        except Exception:
            pass

    # Keyword scoring on all chunks
    all_chunks = get_all_chunks()
    chunk_map = {c["id"]: c for c in all_chunks}

    for chunk in all_chunks:
        heading_lower = chunk["heading"].lower()
        content_lower = chunk["content"].lower()
        kw_score = 0.0
        for term in query_terms:
            if term in heading_lower:
                kw_score += 0.2
            if term in content_lower:
                kw_score += 0.1

        if kw_score > 0:
            existing = next((r for r in results if r["chunk_id"] == chunk["id"]), None)
            if existing:
                existing["keyword_score"] = kw_score
            else:
                results.append({
                    "chunk_id": chunk["id"],
                    "vector_distance": 999,
                    "keyword_score": kw_score,
                })

    # Compute final scores and sort
    for r in results:
        vec_sim = max(0, 1 - r["vector_distance"]) if r["vector_distance"] < 999 else 0
        r["score"] = vec_sim * VECTOR_WEIGHT + r["keyword_score"] * (1 - VECTOR_WEIGHT)
        chunk = chunk_map.get(r["chunk_id"])
        if chunk:
            r["heading"] = chunk["heading"]
            r["content"] = chunk["content"][:500]
            r["file_id"] = chunk["file_id"]

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:top_k]
