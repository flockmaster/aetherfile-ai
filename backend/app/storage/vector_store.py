"""sqlite-vec vector operations for similarity search."""

from __future__ import annotations

import sqlite3
import struct

import sqlite_vec

from .database import get_db


_vec_initialized = False


def _load_vec_extension(db: sqlite3.Connection) -> None:
    """Load sqlite-vec extension into the connection."""
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)


def ensure_vec_table(dimension: int = 3072) -> None:
    """Create the vec0 virtual table if it doesn't exist."""
    global _vec_initialized
    if _vec_initialized:
        return
    db = get_db()
    _load_vec_extension(db)
    db.execute(
        f"CREATE VIRTUAL TABLE IF NOT EXISTS chunk_vectors USING vec0(embedding float[{dimension}])"
    )
    db.commit()
    _vec_initialized = True


def _serialize_f32(vec: list[float]) -> bytes:
    """Serialize float list to little-endian float32 bytes for sqlite-vec."""
    return struct.pack(f"<{len(vec)}f", *vec)


def upsert_vectors(chunk_ids: list[str], embeddings: list[list[float]]) -> None:
    """Insert or replace vectors. sqlite-vec uses rowid, so we maintain a mapping table."""
    db = get_db()
    # Create mapping table if needed
    db.execute("""
        CREATE TABLE IF NOT EXISTS vec_id_map (
            chunk_id TEXT PRIMARY KEY,
            rowid_val INTEGER NOT NULL
        )
    """)

    for chunk_id, emb in zip(chunk_ids, embeddings):
        if not emb:
            continue
        vec_blob = _serialize_f32(emb)

        # Check if exists
        existing = db.execute(
            "SELECT rowid_val FROM vec_id_map WHERE chunk_id = ?", (chunk_id,)
        ).fetchone()

        if existing:
            rid = existing[0]
            db.execute(
                "UPDATE chunk_vectors SET embedding = ? WHERE rowid = ?",
                (vec_blob, rid),
            )
        else:
            cur = db.execute(
                "INSERT INTO chunk_vectors(embedding) VALUES (?)", (vec_blob,)
            )
            db.execute(
                "INSERT INTO vec_id_map(chunk_id, rowid_val) VALUES (?, ?)",
                (chunk_id, cur.lastrowid),
            )
    db.commit()


def search_vectors(
    query_embedding: list[float], top_k: int = 20
) -> list[tuple[str, float]]:
    """Search for nearest vectors. Returns [(chunk_id, distance)]."""
    db = get_db()
    vec_blob = _serialize_f32(query_embedding)
    rows = db.execute(
        """
        SELECT m.chunk_id, v.distance
        FROM chunk_vectors v
        JOIN vec_id_map m ON m.rowid_val = v.rowid
        WHERE v.embedding MATCH ?
        ORDER BY v.distance
        LIMIT ?
        """,
        (vec_blob, top_k),
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def delete_vectors(chunk_ids: list[str]) -> None:
    """Delete vectors for given chunk IDs."""
    if not _vec_initialized:
        return
    db = get_db()
    for chunk_id in chunk_ids:
        try:
            row = db.execute(
                "SELECT rowid_val FROM vec_id_map WHERE chunk_id = ?", (chunk_id,)
            ).fetchone()
        except sqlite3.OperationalError:
            return
        if row:
            db.execute("DELETE FROM chunk_vectors WHERE rowid = ?", (row[0],))
            db.execute("DELETE FROM vec_id_map WHERE chunk_id = ?", (chunk_id,))
    db.commit()


def delete_vectors_by_file(file_id: str) -> None:
    """Delete all vectors belonging to a file (chunk IDs starting with file_id)."""
    if not _vec_initialized:
        return
    db = get_db()
    try:
        rows = db.execute(
            "SELECT chunk_id, rowid_val FROM vec_id_map WHERE chunk_id LIKE ?",
            (f"{file_id}%",),
        ).fetchall()
    except sqlite3.OperationalError:
        return  # table doesn't exist yet
    for r in rows:
        db.execute("DELETE FROM chunk_vectors WHERE rowid = ?", (r[1],))
        db.execute("DELETE FROM vec_id_map WHERE chunk_id = ?", (r[0],))
    db.commit()
