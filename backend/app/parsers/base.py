from abc import ABC, abstractmethod


class BaseParser(ABC):
    """Abstract base class for all file parsers."""

    @classmethod
    @abstractmethod
    def can_handle(cls, filename: str, mime_type: str) -> bool:
        """Return True if this parser can handle the given file."""
        ...

    @abstractmethod
    async def parse(
        self,
        file_bytes: bytes,
        filename: str,
        api_key: str = "",
        base_url: str = "",
        model: str = "",
    ) -> str:
        """Parse file bytes and return Markdown text."""
        ...
