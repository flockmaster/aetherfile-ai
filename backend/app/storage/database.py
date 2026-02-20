"""SQLite database layer — replaces Node.js state.json + IndexedDB."""

from __future__ import annotations

import json
import os
import sqlite3
import struct
import time
from pathlib import Path
from typing import Any

_DB_DIR = Path(__file__).resolve().parent.parent.parent / "data"
_DB_PATH = _DB_DIR / "aetherfile.db"
_FILES_DIR = _DB_DIR / "files"

_conn: sqlite3.Connection | None = None


def get_db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _DB_DIR.mkdir(parents=True, exist_ok=True)
        _FILES_DIR.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


def init_db() -> None:
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS files (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            size INTEGER NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            keywords TEXT NOT NULL DEFAULT '[]',
            embedding BLOB,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id TEXT PRIMARY KEY,
            file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
            heading TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL DEFAULT '',
            embedding BLOB,
            level INTEGER NOT NULL DEFAULT 0,
            parent_id TEXT,
            child_ids TEXT NOT NULL DEFAULT '[]',
            summary TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_chunks_file_id ON chunks(file_id);

        CREATE TABLE IF NOT EXISTS chat_messages (
            id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            related_file_ids TEXT NOT NULL DEFAULT '[]',
            timestamp INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_chat_timestamp ON chat_messages(timestamp);
    """)
    db.commit()


# ---- Embedding serialization helpers ----

def embedding_to_blob(embedding: list[float]) -> bytes:
    return struct.pack(f"{len(embedding)}f", *embedding)


def blob_to_embedding(blob: bytes) -> list[float]:
    if not blob:
        return []
    return list(struct.unpack(f"{len(blob) // 4}f", blob))


# ---- File CRUD ----

def insert_file(
    file_id: str,
    name: str,
    file_type: str,
    size: int,
    content: str,
    category: str = "",
    summary: str = "",
    keywords: list[str] | None = None,
    embedding: list[float] | None = None,
) -> None:
    db = get_db()
    db.execute(
        """INSERT OR REPLACE INTO files
           (id, name, type, size, content, category, summary, keywords, embedding, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            file_id,
            name,
            file_type,
            size,
            content,
            category,
            summary,
            json.dumps(keywords or [], ensure_ascii=False),
            embedding_to_blob(embedding) if embedding else None,
            int(time.time() * 1000),
        ),
    )
    db.commit()


def get_files() -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        "SELECT id, name, type, size, category, summary, keywords, embedding, created_at FROM files ORDER BY created_at DESC"
    ).fetchall()
    result = []
    for r in rows:
        result.append({
            "id": r["id"],
            "name": r["name"],
            "type": r["type"],
            "size": r["size"],
            "category": r["category"],
            "summary": r["summary"],
            "keywords": json.loads(r["keywords"]),
            "embedding": blob_to_embedding(r["embedding"]) if r["embedding"] else [],
            "created_at": r["created_at"],
        })
    return result


def get_file(file_id: str) -> dict[str, Any] | None:
    db = get_db()
    r = db.execute("SELECT * FROM files WHERE id = ?", (file_id,)).fetchone()
    if not r:
        return None
    return {
        "id": r["id"],
        "name": r["name"],
        "type": r["type"],
        "size": r["size"],
        "content": r["content"],
        "category": r["category"],
        "summary": r["summary"],
        "keywords": json.loads(r["keywords"]),
        "embedding": blob_to_embedding(r["embedding"]) if r["embedding"] else [],
        "created_at": r["created_at"],
    }


def delete_file(file_id: str) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM files WHERE id = ?", (file_id,))
    db.commit()
    # Also remove blob file
    blob_path = _FILES_DIR / f"{file_id}.bin"
    if blob_path.exists():
        blob_path.unlink()
    return cur.rowcount > 0


# ---- Chunk CRUD ----

def insert_chunks(file_id: str, chunks: list[dict[str, Any]]) -> None:
    db = get_db()
    for i, c in enumerate(chunks):
        db.execute(
            """INSERT OR REPLACE INTO chunks
               (id, file_id, heading, content, embedding, level, parent_id, child_ids, summary, position)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                c["id"],
                file_id,
                c.get("heading", ""),
                c.get("content", ""),
                embedding_to_blob(c["embedding"]) if c.get("embedding") else None,
                c.get("level", 0),
                c.get("parent_id"),
                json.dumps(c.get("child_ids", []), ensure_ascii=False),
                c.get("summary", ""),
                i,
            ),
        )
    db.commit()


def get_chunks_by_file(file_id: str) -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM chunks WHERE file_id = ? ORDER BY position", (file_id,)
    ).fetchall()
    return [
        {
            "id": r["id"],
            "file_id": r["file_id"],
            "heading": r["heading"],
            "content": r["content"],
            "embedding": blob_to_embedding(r["embedding"]) if r["embedding"] else [],
            "level": r["level"],
            "parent_id": r["parent_id"],
            "child_ids": json.loads(r["child_ids"]),
            "summary": r["summary"],
            "position": r["position"],
        }
        for r in rows
    ]


def get_all_chunks() -> list[dict[str, Any]]:
    """Get all chunks across all files (for RAG search)."""
    db = get_db()
    rows = db.execute("SELECT * FROM chunks ORDER BY file_id, position").fetchall()
    return [
        {
            "id": r["id"],
            "file_id": r["file_id"],
            "heading": r["heading"],
            "content": r["content"],
            "embedding": blob_to_embedding(r["embedding"]) if r["embedding"] else [],
            "level": r["level"],
            "parent_id": r["parent_id"],
            "child_ids": json.loads(r["child_ids"]),
            "summary": r["summary"],
        }
        for r in rows
    ]


# ---- File blob storage ----

def save_file_blob(file_id: str, data: bytes) -> None:
    _FILES_DIR.mkdir(parents=True, exist_ok=True)
    (_FILES_DIR / f"{file_id}.bin").write_bytes(data)


def get_file_blob(file_id: str) -> bytes | None:
    p = _FILES_DIR / f"{file_id}.bin"
    return p.read_bytes() if p.exists() else None


# ---- Chat messages ----

def insert_chat_message(
    msg_id: str, role: str, content: str, related_file_ids: list[str] | None = None
) -> None:
    db = get_db()
    db.execute(
        "INSERT INTO chat_messages (id, role, content, related_file_ids, timestamp) VALUES (?, ?, ?, ?, ?)",
        (
            msg_id,
            role,
            content,
            json.dumps(related_file_ids or [], ensure_ascii=False),
            int(time.time() * 1000),
        ),
    )
    db.commit()


def get_chat_messages(limit: int = 50) -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM chat_messages ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    return [
        {
            "id": r["id"],
            "role": r["role"],
            "content": r["content"],
            "related_file_ids": json.loads(r["related_file_ids"]),
            "timestamp": r["timestamp"],
        }
        for r in reversed(rows)  # reverse to get chronological order
    ]
