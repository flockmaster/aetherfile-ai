"""Unified LLM service — Embedding, Chat, metadata generation.

Supports both Gemini Native API and OpenAI-compatible endpoints.
"""

from __future__ import annotations

import json
import re

import httpx

from ..config import (
    get_gemini_config,
    DEFAULT_EMBEDDING_MODEL,
    EMBEDDING_MAX_CHARS,
    SUMMARY_BATCH_SIZE,
    MAX_CHARS_PER_GROUP,
)


def _is_gemini_native(base_url: str) -> bool:
    return bool(re.search(r"generativelanguage\.googleapis\.com", base_url, re.I))


def _extract_gemini_text(data: dict) -> str:
    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    return "\n".join(p.get("text", "") for p in parts).strip()


# =====================================================================
# Core LLM call
# =====================================================================


async def call_llm(
    prompt: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
    temperature: float = 0,
    timeout: float = 60,
) -> str:
    """Call LLM with a text prompt. Returns raw response text."""
    cfg = get_gemini_config(api_key, base_url, model)
    if not cfg["api_key"]:
        return ""

    async with httpx.AsyncClient(timeout=timeout) as client:
        if _is_gemini_native(cfg["base_url"]):
            url = (
                f"{cfg['base_url']}/models/{cfg['model']}:generateContent"
                f"?key={cfg['api_key']}"
            )
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": temperature},
            }
            resp = await client.post(url, json=body)
            if resp.status_code != 200:
                return ""
            return _extract_gemini_text(resp.json())
        else:
            url = f"{cfg['base_url']}/chat/completions"
            body = {
                "model": cfg["model"],
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
            }
            resp = await client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {cfg['api_key']}"},
            )
            if resp.status_code != 200:
                return ""
            data = resp.json()
            return (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )


async def call_gemini_vision(
    client: httpx.AsyncClient,
    cfg: dict[str, str],
    img_b64: str,
    prompt: str,
) -> str:
    """Call LLM Vision API with a JPEG image (base64)."""
    if _is_gemini_native(cfg["base_url"]):
        url = (
            f"{cfg['base_url']}/models/{cfg['model']}:generateContent"
            f"?key={cfg['api_key']}"
        )
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": "image/jpeg", "data": img_b64}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0},
        }
        resp = await client.post(url, json=body)
        if resp.status_code != 200:
            return ""
        return _extract_gemini_text(resp.json())
    else:
        url = f"{cfg['base_url']}/chat/completions"
        body = {
            "model": cfg["model"],
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"},
                        },
                    ],
                }
            ],
            "temperature": 0,
        }
        resp = await client.post(
            url,
            json=body,
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
        )
        if resp.status_code != 200:
            return ""
        data = resp.json()
        return (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )


# =====================================================================
# Embedding
# =====================================================================


async def get_text_embedding(
    text: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> list[float] | None:
    """Generate embedding for a text string. Returns None on failure."""
    cfg = get_gemini_config(api_key, base_url, model)
    if not cfg["api_key"]:
        return None

    text = text[:EMBEDDING_MAX_CHARS]
    embedding_model = model.strip() or DEFAULT_EMBEDDING_MODEL

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            if _is_gemini_native(cfg["base_url"]):
                url = (
                    f"{cfg['base_url']}/models/{embedding_model}:embedContent"
                    f"?key={cfg['api_key']}"
                )
                body = {"content": {"parts": [{"text": text}]}}
                resp = await client.post(url, json=body)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                values = data.get("embedding", {}).get("values")
                return values if values else None
            else:
                # OpenAI-compatible
                url = f"{cfg['base_url']}/embeddings"
                body = {"model": embedding_model, "input": text}
                resp = await client.post(
                    url,
                    json=body,
                    headers={"Authorization": f"Bearer {cfg['api_key']}"},
                )
                if resp.status_code != 200:
                    return None
                data = resp.json()
                emb_data = data.get("data", [{}])
                if emb_data:
                    return emb_data[0].get("embedding")
                return None
    except Exception:
        return None


# =====================================================================
# File metadata generation (from analyzeFileContent)
# =====================================================================


def _clean_json_string(text: str) -> str:
    """Extract JSON from LLM response that may contain markdown fences."""
    # Remove ```json ... ``` wrapping
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        return m.group(1).strip()
    return text.strip()


async def generate_file_metadata(
    filename: str,
    content: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict:
    """Generate category, summary, keywords for a file via LLM."""
    truncated = content[:6000]
    prompt = (
        "请分析以下文件内容，返回 JSON 格式：\n"
        '{"category":"分类（如 技术文档/财务报告/会议记录 等）",'
        '"summary":"一句话摘要（50字以内）",'
        '"keywords":["关键词1","关键词2","关键词3"]}\n\n'
        "只输出 JSON，不要任何说明。\n\n"
        f"文件名：{filename}\n"
        f"内容：\n{truncated}"
    )
    raw = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model, temperature=0.1)
    if not raw:
        return {"category": "", "summary": "", "keywords": []}

    try:
        parsed = json.loads(_clean_json_string(raw))
        return {
            "category": str(parsed.get("category", "")).strip(),
            "summary": str(parsed.get("summary", "")).strip(),
            "keywords": [str(k) for k in parsed.get("keywords", []) if k],
        }
    except (json.JSONDecodeError, AttributeError):
        return {"category": "", "summary": "", "keywords": []}


# =====================================================================
# Chunk summaries (batch)
# =====================================================================


async def generate_chunk_summaries(
    chunks: list[dict],
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict[str, str]:
    """Generate summaries for chunks in batches. Returns {chunk_id: summary}."""
    result: dict[str, str] = {}
    if not chunks:
        return result

    for batch_start in range(0, len(chunks), SUMMARY_BATCH_SIZE):
        batch = chunks[batch_start : batch_start + SUMMARY_BATCH_SIZE]
        index_text = "\n".join(
            f"[{i}] {c.get('heading', '')}: {c.get('content', '')[:200]}"
            for i, c in enumerate(batch)
        )

        prompt = (
            f"以下是 {len(batch)} 个文档片段的标题和开头。为每个片段生成一句简短摘要（20字以内）。\n"
            "严格返回 JSON 数组，按顺序对应：[\"摘要1\", \"摘要2\", ...]\n"
            "只输出 JSON。\n\n"
            f"{index_text}"
        )

        raw = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model)
        if not raw:
            continue

        try:
            summaries = json.loads(_clean_json_string(raw))
            if isinstance(summaries, list):
                for i, c in enumerate(batch):
                    if i < len(summaries) and isinstance(summaries[i], str):
                        result[c["id"]] = summaries[i]
        except (json.JSONDecodeError, TypeError):
            continue

    return result


# =====================================================================
# Document structure generation (for plain text → Markdown headings)
# =====================================================================


def _split_doc_into_groups(content: str, max_chars: int = MAX_CHARS_PER_GROUP) -> list[str]:
    """Split document into groups at paragraph boundaries."""
    paragraphs = re.split(r"\n{2,}", content)
    groups: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        if current_len + len(para) > max_chars and current:
            groups.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para)

    if current:
        groups.append("\n\n".join(current))
    return groups


async def generate_document_structure(
    content: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> str | None:
    """Add Markdown headings to plain text via LLM. Returns structured text or None."""
    groups = _split_doc_into_groups(content)
    structured_parts: list[str] = []
    last_heading = ""

    for i, group in enumerate(groups):
        is_first = i == 0
        if is_first:
            prompt = (
                "请分析以下文档的逻辑结构，在适当位置插入 Markdown 标题（# 到 ####）。\n"
                "保留原文所有内容，只添加标题行，不要修改、删除或改写原文。\n\n"
                f"{group}"
            )
        else:
            ctx = f"（当前最后一个标题为：{last_heading}）" if last_heading else ""
            prompt = (
                f"继续为后续内容添加 Markdown 标题，保持与前面一致的层级{ctx}。\n"
                "保留原文所有内容，只添加标题行。\n\n"
                f"{group}"
            )

        raw = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model, temperature=0.1)
        if not raw:
            structured_parts.append(group)
            continue

        # Verify content preservation: check word overlap > 40%
        original_words = set(re.findall(r"\S+", group))
        result_words = set(re.findall(r"\S+", raw))
        if original_words:
            overlap = len(original_words & result_words) / len(original_words)
            if overlap < 0.4:
                structured_parts.append(group)
                continue

        structured_parts.append(raw)

        # Track last heading for context continuity
        headings = re.findall(r"^(#{1,4})\s+(.+)", raw, re.MULTILINE)
        if headings:
            last_heading = headings[-1][1].strip()

    combined = "\n\n".join(structured_parts)

    # Must contain at least one heading to be useful
    if not re.search(r"^#{1,4}\s+.+", combined, re.MULTILINE):
        return None

    return combined
