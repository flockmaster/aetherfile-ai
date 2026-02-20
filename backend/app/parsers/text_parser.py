from .base import BaseParser


class TextParser(BaseParser):
    """Parse plain text files (txt, md, json, csv, etc.)."""

    TEXT_EXTENSIONS = {".txt", ".md", ".js", ".ts", ".json", ".csv", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".sh", ".py", ".java", ".c", ".cpp", ".h", ".go", ".rs", ".rb", ".php", ".html", ".css", ".sql"}

    @classmethod
    def can_handle(cls, filename: str, mime_type: str) -> bool:
        lower = filename.lower()
        if any(lower.endswith(ext) for ext in cls.TEXT_EXTENSIONS):
            return True
        if mime_type.startswith("text/"):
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
        for encoding in ("utf-8", "gbk", "latin-1"):
            try:
                return file_bytes.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                continue
        return file_bytes.decode("utf-8", errors="replace")
