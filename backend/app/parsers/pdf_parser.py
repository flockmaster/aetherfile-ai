"""PDF parser with TOC detection, structured Markdown output, and Gemini OCR fallback.

Ported from the TypeScript implementation in utils/fileParser.ts.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass

import fitz  # pymupdf
import httpx

from .base import BaseParser
from ..config import get_gemini_config, OCR_TEXT_MIN_LENGTH, OCR_MAX_PAGES
from ..services.llm_service import call_llm, call_gemini_vision


@dataclass
class TocEntry:
    title: str
    level: int  # 1 = h1, 2 = h2, 3 = h3
    page_num: int


class PdfParser(BaseParser):
    """Parse PDF files using PyMuPDF with TOC detection and Gemini OCR fallback."""

    @classmethod
    def can_handle(cls, filename: str, mime_type: str) -> bool:
        if filename.lower().endswith(".pdf"):
            return True
        if mime_type == "application/pdf":
            return True
        return False

    async def parse(
        self,
        file_bytes: bytes,
        filename: str,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
    ) -> str:
        doc = fitz.open(stream=file_bytes, filetype="pdf")

        # Extract per-page text
        page_texts: list[str] = []
        for page in doc:
            page_texts.append(page.get_text())

        plain_text = " ".join(page_texts)
        plain_text = re.sub(r"\s+", " ", plain_text).strip()

        # OCR fallback for scanned / image-only PDFs
        if len(plain_text) < OCR_TEXT_MIN_LENGTH:
            ocr_text = await self._ocr_with_gemini(doc, api_key, base_url, model)
            if len(ocr_text.strip()) >= OCR_TEXT_MIN_LENGTH:
                doc.close()
                return ocr_text
            doc.close()
            return (
                "[提示] 该 PDF 可能为扫描版或图片版，当前仅提取到极少文本，"
                "且 OCR 回退未提取到有效内容。"
            )

        # Mode 1: Regex TOC detection (fast, zero LLM cost)
        toc = _detect_toc(page_texts)

        # Mode 2: LLM TOC detection fallback
        if toc is None:
            toc = await _detect_toc_with_llm(page_texts, api_key, base_url, model)

        if toc is not None:
            offset = _calculate_page_offset(page_texts, toc)
            validated = _validate_toc_mapping(page_texts, toc, offset)
            if validated is not None:
                doc.close()
                return _build_structured_text(page_texts, validated, offset)

        # Mode 3: No TOC → page-tagged plain text
        doc.close()
        return "\n\n".join(
            f"[Page {i + 1}]\n{text}" for i, text in enumerate(page_texts)
        )

    # -----------------------------------------------------------------
    # Gemini Vision OCR
    # -----------------------------------------------------------------

    async def _ocr_with_gemini(
        self,
        doc: fitz.Document,
        api_key: str,
        base_url: str,
        model: str,
    ) -> str:
        cfg = get_gemini_config(api_key, base_url, model)
        if not cfg["api_key"]:
            return ""

        pages = min(len(doc), OCR_MAX_PAGES)
        chunks: list[str] = []

        async with httpx.AsyncClient(timeout=60) as client:
            for i in range(pages):
                page = doc[i]
                mat = fitz.Matrix(2.0, 2.0)
                pix = page.get_pixmap(matrix=mat)
                img_bytes = pix.tobytes("jpeg")
                img_b64 = base64.b64encode(img_bytes).decode()

                text = await call_gemini_vision(
                    client,
                    cfg,
                    img_b64,
                    "请做 OCR：逐字提取图片中的文字，只输出纯文本，不要解释。",
                )
                if text:
                    chunks.append(f"[Page {i + 1} OCR]\n{text}")

        return "\n\n".join(chunks)


# =====================================================================
# TOC Detection (regex-based)
# =====================================================================


def _detect_toc(page_texts: list[str]) -> list[TocEntry] | None:
    scan_pages = min(15, len(page_texts))
    scan_text = "\n".join(page_texts[:scan_pages])
    lines = scan_text.split("\n")

    toc_line_pattern = re.compile(
        r"^(\s{0,8})(.{2,60})[\s.\-–·]{2,}(\d{1,4})\s*$"
    )
    entries: list[TocEntry] = []

    for line in lines:
        m = toc_line_pattern.match(line)
        if not m:
            continue
        indent = len(m.group(1))
        title = m.group(2).strip()
        page_num = int(m.group(3))

        if len(title) < 2 or re.fullmatch(r"\d+", title):
            continue
        if page_num < 1 or page_num > 9999:
            continue

        level = 1 if indent == 0 else (2 if indent <= 3 else 3)
        entries.append(TocEntry(title=title, level=level, page_num=page_num))

    if len(entries) < 3:
        return None

    ascending = sum(
        1
        for i in range(1, len(entries))
        if entries[i].page_num >= entries[i - 1].page_num
    )
    if ascending / (len(entries) - 1) < 0.6:
        return None

    return entries


# =====================================================================
# Page offset calculation
# =====================================================================


def _calculate_page_offset(
    page_texts: list[str], toc: list[TocEntry]
) -> int:
    candidates = [e for e in toc if e.level == 1 and e.page_num > 0][:5]
    if not candidates:
        return 0

    search_start = min(2, len(page_texts) - 1)
    offsets: list[int] = []

    for entry in candidates:
        title_norm = re.sub(r"\s+", "", entry.title).lower()
        if len(title_norm) < 3:
            continue
        for i in range(search_start, len(page_texts)):
            page_norm = re.sub(r"\s+", "", page_texts[i]).lower()
            if title_norm in page_norm:
                offsets.append((i + 1) - entry.page_num)
                break

    if not offsets:
        return 0

    freq: dict[int, int] = {}
    for o in offsets:
        freq[o] = freq.get(o, 0) + 1
    return max(freq, key=lambda k: freq[k])


# =====================================================================
# TOC validation
# =====================================================================


def _validate_toc_mapping(
    page_texts: list[str],
    toc: list[TocEntry],
    offset: int,
) -> list[TocEntry] | None:
    step = max(1, len(toc) // 10)
    sample_indices = [i for i in range(0, len(toc), step)][:10]

    if not sample_indices:
        return toc

    corrected = [
        TocEntry(title=e.title, level=e.level, page_num=e.page_num) for e in toc
    ]
    verified = 0

    for idx in sample_indices:
        entry = toc[idx]
        title_norm = re.sub(r"\s+", "", entry.title).lower()

        if len(title_norm) < 3:
            verified += 1
            continue

        expected = entry.page_num + offset - 1
        search_min = max(0, expected - 2)
        search_max = min(len(page_texts) - 1, expected + 2)

        for i in range(search_min, search_max + 1):
            page_norm = re.sub(r"\s+", "", page_texts[i]).lower()
            if title_norm in page_norm:
                if i != expected:
                    corrected[idx].page_num = (i + 1) - offset
                verified += 1
                break

    if len(sample_indices) > 3 and verified / len(sample_indices) < 0.3:
        return None

    return corrected


# =====================================================================
# Build structured text
# =====================================================================


def _build_structured_text(
    page_texts: list[str],
    toc: list[TocEntry],
    offset: int = 0,
) -> str:
    sorted_toc = sorted(toc, key=lambda e: e.page_num)
    result: list[str] = []
    toc_idx = 0

    for i, text in enumerate(page_texts):
        page_num = i + 1
        while (
            toc_idx < len(sorted_toc)
            and sorted_toc[toc_idx].page_num + offset == page_num
        ):
            entry = sorted_toc[toc_idx]
            result.append(f"\n{'#' * entry.level} {entry.title}\n")
            toc_idx += 1

        text = text.strip()
        if text:
            result.append(text)

    return "\n\n".join(result)


# =====================================================================
# LLM-based TOC detection
# =====================================================================


async def _detect_toc_with_llm(
    page_texts: list[str],
    api_key: str,
    base_url: str,
    model: str,
) -> list[TocEntry] | None:
    cfg = get_gemini_config(api_key, base_url, model)
    if not cfg["api_key"]:
        return None

    scan_pages = min(10, len(page_texts))
    combined = "\n\n".join(
        f"[第{i + 1}页]\n{page_texts[i]}" for i in range(scan_pages)
    )[:8000]

    prompt = (
        "以下是一份 PDF 文档前几页的文本内容。请判断其中是否包含目录（Table of Contents / 目录）。\n\n"
        "如果有目录，请提取所有目录条目，严格返回 JSON 数组，格式：\n"
        '[{"title":"章节标题","level":1,"pageNum":5},...]\n\n'
        "字段说明：\n"
        "- title: 条目标题文字\n"
        "- level: 1=一级标题, 2=二级标题, 3=三级标题\n"
        "- pageNum: 目录中标注的页码（整数）；若无页码则填 -1\n\n"
        "如果没有目录，返回空数组 []\n"
        "只输出 JSON，不要任何说明文字。\n\n"
        f"文档内容：\n{combined}"
    )

    try:
        raw_text = await call_llm(prompt, api_key=api_key, base_url=base_url, model=model)
        if not raw_text:
            return None

        json_match = re.search(r"\[[\s\S]*\]", raw_text)
        if not json_match:
            return None

        parsed = json.loads(json_match.group(0))
        if not isinstance(parsed, list) or len(parsed) == 0:
            return None

        entries: list[TocEntry] = []
        for e in parsed:
            title = str(e.get("title", "")).strip()
            if len(title) < 2:
                continue
            level_raw = e.get("level", 1)
            page_num_raw = e.get("pageNum", -1)
            level = max(1, min(3, int(round(float(level_raw)))))
            page_num = int(float(page_num_raw))
            if page_num < 1 or page_num >= 9999:
                continue
            entries.append(TocEntry(title=title, level=level, page_num=page_num))

        if len(entries) < 3:
            return None

        ascending = sum(
            1
            for i in range(1, len(entries))
            if entries[i].page_num >= entries[i - 1].page_num
        )
        if len(entries) > 1 and ascending / (len(entries) - 1) < 0.6:
            return None

        return entries
    except Exception:
        return None
