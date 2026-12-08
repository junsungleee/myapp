"""F10 실적 누적 저장 테스트 (임시 DB 사용, 실제 data/app.db는 건드리지 않는다)."""

import pandas as pd

import db
from core.history import merge_with_stored, overlapping_months, stored_summary


def _frame(rows):
    return pd.DataFrame(
        [(i + 2, d, name, "B", amount) for i, (d, name, amount) in enumerate(rows)],
        columns=["줄번호", "일자", "기관명", "채권명", "수익"],
    ).assign(일자=lambda f: pd.to_datetime(f["일자"]))


OCT = _frame([("2026-10-05", "국민연금", 100), ("2026-10-20", "Alpha Capital", 2500.25)])
NOV = _frame([("2026-11-03", "국민연금", 300)])


def test_저장_후_읽기_금액_그대로(tmp_path):
    path = tmp_path / "t.db"
    assert db.save_records(OCT, path) == ["2026-10"]
    stored = db.load_records(path)
    assert list(stored["수익"]) == [100, 2500.25]
    assert list(stored["기관명"]) == ["국민연금", "Alpha Capital"]
    assert db.stored_months(path) == {"2026-10": 2}


def test_같은_달은_이번_내용으로_바꿈(tmp_path):
    path = tmp_path / "t.db"
    db.save_records(OCT, path)
    db.save_records(NOV, path)
    db.save_records(_frame([("2026-10-31", "국민연금", 7)]), path)  # 10월 다시 올림
    assert db.stored_months(path) == {"2026-10": 1, "2026-11": 1}
    assert sorted(db.load_records(path)["수익"]) == [7, 300]


def test_저장된_실적과_이번_파일_합치기():
    stored = pd.concat([OCT, _frame([("2026-11-01", "옛 11월", 999)])])[["일자", "기관명", "채권명", "수익"]]
    merged = merge_with_stored(NOV, stored)
    # 10월은 저장분, 11월은 이번 파일만 (저장된 11월 999는 무시)
    assert list(merged["수익"]) == [100, 2500.25, 300]
    assert list(merged["줄번호"]) == [0, 0, 2]  # 저장된 줄은 원본 줄번호 없음
    assert merge_with_stored(NOV, stored.iloc[0:0]).equals(NOV)


def test_겹치는_달과_요약():
    assert overlapping_months(NOV, {"2026-10": 2, "2026-11": 5}) == ["2026-11"]
    assert stored_summary({"2026-10": 2, "2026-11": 1}) == "2026-10 ~ 2026-11 (2개월, 3줄)"
    assert stored_summary({}) is None
