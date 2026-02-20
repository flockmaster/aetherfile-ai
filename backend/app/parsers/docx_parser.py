from io import BytesIO

import mammoth
from markdownify import markdownify as md

from .base import BaseParser


class DocxParser(BaseParser):
    """Parse DOCX files using mammoth → HTML → markdownify → Markdown."""

    @classmethod
    def can_handle(cls, filename: str, mime_type: str) -> bool:
        if filename.lower().endswith(".docx"):
            return True
        if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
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
        result = mammoth.convert_to_html(BytesIO(file_bytes))
        html = result.value
        if not html or not html.strip():
            return ""

        markdown = md(html, heading_style="ATX", strip=["img"])

        # Clean up excessive whitespace
        import re
        markdown = re.sub(r"\n{3,}", "\n\n", markdown)
        markdown = markdown.strip()
        return markdown
