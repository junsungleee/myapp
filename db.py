"""SQLite 연결과 기관 목록(institutions) 테이블.

기관 목록은 사용자가 확인한 기관만 저장한다. (F4 확인 후에만 save_* 호출)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from config import DB_PATH

# 기관성격 4종 (PRD F3)
CATEGORIES = ("리테일", "기관", "해외기관", "커스터디")

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS institutions (
    name        TEXT PRIMARY KEY,
    category    TEXT NOT NULL CHECK (category IN ({", ".join(repr(c) for c in CATEGORIES)})),
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """DB에 연결하고, 테이블이 없으면 만든다."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(_SCHEMA)
    return conn


def get_all_institutions(db_path: Path | str = DB_PATH) -> dict[str, str]:
    """저장된 기관 목록을 {기관명: 기관성격}으로 돌려준다."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT name, category FROM institutions ORDER BY name").fetchall()
    finally:
        conn.close()
    return {name: category for name, category in rows}


def save_institutions(items: Iterable[tuple[str, str]], db_path: Path | str = DB_PATH) -> None:
    """(기관명, 기관성격) 목록을 저장한다. 이미 있는 기관은 성격을 갱신한다."""
    cleaned = []
    for name, category in items:
        name = str(name).strip()
        if not name:
            raise ValueError("기관명이 비어 있습니다.")
        if category not in CATEGORIES:
            raise ValueError(f"알 수 없는 기관성격입니다: {category}")
        cleaned.append((name, category))

    conn = get_connection(db_path)
    try:
        with conn:  # 하나라도 실패하면 전체 취소
            conn.executemany(
                """
                INSERT INTO institutions (name, category) VALUES (?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    category = excluded.category,
                    updated_at = datetime('now', 'localtime')
                """,
                cleaned,
            )
    finally:
        conn.close()


def save_institution(name: str, category: str, db_path: Path | str = DB_PATH) -> None:
    """기관 1개를 저장한다."""
    save_institutions([(name, category)], db_path)
