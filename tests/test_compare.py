"""F8 비교 테스트. 기대값은 손으로 계산한 값이다."""

import pandas as pd
import pytest

from core.compare import (
    KIND_MONTH,
    KIND_QUARTER,
    KIND_YEAR,
    NO_DATA_TEXT,
    available_kinds,
    change_rate,
    compare,
    periods,
)

KNOWN = {"국민연금": "기관"}  # 나머지는 규칙: "A증권 채권상품"=리테일, "Alpha Capital"=해외기관

DATA = pd.DataFrame(
    [
        ("2025-12-15", "국민연금", 40),
        ("2026-01-10", "국민연금", 100),
        ("2026-01-20", "A증권 채권상품", 20),
        ("2026-02-05", "국민연금", 50),
        ("2026-03-05", "Alpha Capital", 30),
        ("2026-04-01", "국민연금", 200),
        ("2026-05-02", "A증권 채권상품", 70),
        ("2026-05-31", "국민연금", 10),
    ],
    columns=["일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")


def _row(result, group):
    return result.summary[result.summary["구분"] == group].iloc[0]


def test_기간_계산():
    prev, cur = periods(KIND_MONTH, 2026, 1)
    assert (prev.start, prev.end, cur.start) == ((2025, 12), (2025, 12), (2026, 1))
    assert f"{prev.label} vs {cur.label}" == "2025년 12월 vs 2026년 1월"

    prev, cur = periods(KIND_QUARTER, 2026, 5)
    assert (prev.start, prev.end) == ((2026, 1), (2026, 3))
    assert (cur.start, cur.end) == ((2026, 4), (2026, 5))
    assert cur.label == "2026년 2분기 (진행 중)"

    prev, cur = periods(KIND_QUARTER, 2026, 3)  # 1분기 → 직전 분기는 작년 4분기, 3월이면 진행 중 아님
    assert (prev.start, prev.end, prev.label) == ((2025, 10), (2025, 12), "2025년 4분기")
    assert cur.label == "2026년 1분기"

    prev, cur = periods(KIND_YEAR, 2026, 11)
    assert (prev.start, prev.end, cur.start, cur.end) == ((2025, 1), (2025, 11), (2026, 1), (2026, 11))
    assert prev.label == "2025년 1~11월"


def test_전월_대비_손계산():
    r = compare(DATA, KNOWN, 2026, 5, KIND_MONTH)  # 4월 vs 5월
    assert r.period_text == "2026년 4월 vs 2026년 5월"
    assert list(r.summary["구분"]) == ["리테일", "기관", "해외기관", "커스터디", "전체"]
    assert list(_row(r, "기관")[["비교 대상", "이번", "증감액"]]) == [200, 10, -190]
    assert _row(r, "기관")["증감률(%)"] == pytest.approx(-95.0)
    assert list(_row(r, "리테일")[["비교 대상", "이번", "증감액"]]) == [0, 70, 70]
    assert _row(r, "리테일")["증감률(%)"] is None  # 비교 대상 0 → 계산 불가
    assert list(_row(r, "전체")[["비교 대상", "이번", "증감액"]]) == [200, 80, -120]


def test_전분기_대비_손계산():
    r = compare(DATA, KNOWN, 2026, 5, KIND_QUARTER)  # 1분기 전체 vs 4~5월
    total = _row(r, "전체")
    assert [total["비교 대상"], total["이번"], total["증감액"]] == [200, 280, 80]
    assert total["증감률(%)"] == pytest.approx(40.0)
    assert [_row(r, "해외기관")["비교 대상"], _row(r, "해외기관")["이번"]] == [30, 0]


def test_전년도_데이터_없으면_비교_불가():
    assert compare(DATA, KNOWN, 2026, 5, KIND_YEAR) is None  # 2025년 1~5월 데이터 없음
    assert available_kinds(DATA, 2026, 5) == {KIND_MONTH: True, KIND_QUARTER: True, KIND_YEAR: False}
    assert NO_DATA_TEXT == "비교할 이전 기간 데이터가 없습니다"


def test_1월_전월은_전년_12월():
    r = compare(DATA, KNOWN, 2026, 1, KIND_MONTH)
    assert list(_row(r, "기관")[["비교 대상", "이번"]]) == [40, 100]
    assert available_kinds(DATA, 2026, 1)[KIND_QUARTER] is True  # 2025년 4분기에 12월 데이터 있음


def test_소수_증감액_오차_없음():
    data = pd.DataFrame(
        {"일자": pd.to_datetime(["2026-01-05", "2026-02-05"]), "기관명": ["국민연금", "국민연금"], "수익": [0.3, 0.1]}
    )
    r = compare(data, KNOWN, 2026, 2, KIND_MONTH)
    assert _row(r, "기관")["증감액"] == -0.2


def test_증감률():
    assert change_rate(0, 10) is None
    assert change_rate(200, 250) == pytest.approx(25.0)
    assert change_rate(-100, -50) == pytest.approx(50.0)  # 음수 기준은 절대값으로 나눔
