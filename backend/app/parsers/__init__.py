from .pdf_parser import PdfParser
from .docx_parser import DocxParser
from .text_parser import TextParser
from .base import BaseParser

# Registered parsers in priority order
PARSERS: list[type[BaseParser]] = [PdfParser, DocxParser, TextParser]


def get_parser(filename: str, mime_type: str) -> BaseParser:
    for cls in PARSERS:
        if cls.can_handle(filename, mime_type):
            return cls()
    return TextParser()  # fallback
