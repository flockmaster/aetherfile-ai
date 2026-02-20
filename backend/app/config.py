import os
import re

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
OCR_TEXT_MIN_LENGTH = 120
OCR_MAX_PAGES = 20
EMBEDDING_MAX_CHARS = 8000
SUMMARY_BATCH_SIZE = 60
MAX_CHARS_PER_GROUP = 12000

# Chunking
MIN_CHUNK_LENGTH = 100
MAX_CHUNK_LENGTH = 2000
IDEAL_CHUNK_LENGTH = 1200

# RAG
VECTOR_WEIGHT = 0.85
KEYWORD_THRESHOLD = 0.12


def normalize_base_url(value: str) -> str:
    """Strip trailing slashes and known API path suffixes."""
    normalized = value.strip().rstrip("/")
    if not normalized:
        return ""
    normalized = re.sub(r"/chat/completions$", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"/embeddings$", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(
        r"/models/[^/]+:(generateContent|embedContent)$",
        "",
        normalized,
        flags=re.IGNORECASE,
    )
    return normalized


def get_gemini_config(
    api_key: str = "", base_url: str = "", model: str = ""
) -> dict[str, str]:
    """Resolve Gemini config from explicit args, then env, then defaults."""
    resolved_key = api_key or os.getenv("GEMINI_API_KEY", "") or os.getenv("API_KEY", "")
    resolved_base = normalize_base_url(base_url) or DEFAULT_GEMINI_BASE_URL
    resolved_model = model.strip() or DEFAULT_GEMINI_MODEL
    return {
        "api_key": resolved_key.strip(),
        "base_url": resolved_base,
        "model": resolved_model,
    }


# ---- 飞书配置 ----

FEISHU_FILE_SIZE_LIMIT = 25 * 1024 * 1024  # 25 MB


def get_feishu_config() -> dict[str, str]:
    """Resolve Feishu bot config from environment variables."""
    return {
        "app_id": os.getenv("FEISHU_APP_ID", ""),
        "app_secret": os.getenv("FEISHU_APP_SECRET", ""),
        "verification_token": os.getenv("FEISHU_VERIFICATION_TOKEN", ""),
        "encrypt_key": os.getenv("FEISHU_ENCRYPT_KEY", ""),
    }


def is_feishu_configured() -> bool:
    """Check if Feishu credentials are present."""
    cfg = get_feishu_config()
    return bool(cfg["app_id"] and cfg["app_secret"])
