"""SQLite 연결: 기관 목록(institutions), 누적 실적(records) 테이블.

기관 목록은 사용자가 확인한 기관만 저장한다. (F4 확인 후에만 save_* 호출)
누적 실적은 [검토 완료] 때 달 단위로 저장한다. (F10, 이번 파일에 있는 달은 이번 파일 내용으로 바꿈)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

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
CREATE TABLE IF NOT EXISTS records (
    day         TEXT NOT NULL,   -- YYYY-MM-DD
    month       TEXT NOT NULL,   -- YYYY-MM (달 단위로 바꿔 넣기 위해)
    institution TEXT NOT NULL,
    bond        TEXT NOT NULL,
    amount      NOT NULL,        -- 원본 숫자 그대로 (정수는 정수, 소수는 실수)
    saved_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_records_month ON records (month);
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


# ---------- 누적 실적 (F10) ----------

RECORD_COLUMNS = ["일자", "기관명", "채권명", "수익"]


def _plain(value):
    """numpy 숫자를 파이썬 숫자로 (값은 그대로)."""
    return value.item() if hasattr(value, "item") else value


def save_records(data: pd.DataFrame, db_path: Path | str = DB_PATH) -> list[str]:
    """중복 제외 후 데이터를 저장한다. 이번 데이터에 있는 달은 지우고 다시 넣는다. 저장한 달 목록을 돌려준다."""
    months = sorted(data["일자"].dt.strftime("%Y-%m").unique())
    rows = [
        (day.strftime("%Y-%m-%d"), day.strftime("%Y-%m"), name, bond, _plain(amount))
        for day, name, bond, amount in data[RECORD_COLUMNS].itertuples(index=False)
    ]
    conn = get_connection(db_path)
    try:
        with conn:  # 하나라도 실패하면 전체 취소
            conn.executemany("DELETE FROM records WHERE month = ?", [(m,) for m in months])
            conn.executemany(
                "INSERT INTO records (day, month, institution, bond, amount) VALUES (?, ?, ?, ?, ?)", rows
            )
    finally:
        conn.close()
    return months


def load_records(db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """저장된 실적 전체. 열: 일자·기관명·채권명·수익."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT day, institution, bond, amount FROM records ORDER BY day, rowid").fetchall()
    finally:
        conn.close()
    frame = pd.DataFrame(rows, columns=RECORD_COLUMNS)
    frame["일자"] = pd.to_datetime(frame["일자"])
    return frame


def stored_months(db_path: Path | str = DB_PATH) -> dict[str, int]:
    """저장된 달 → 줄 수."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT month, COUNT(*) FROM records GROUP BY month ORDER BY month").fetchall()
    finally:
        conn.close()
    return dict(rows)
