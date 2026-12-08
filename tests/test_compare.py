"""F8 비교 테스트. 기대값은 손으로 계산한 값이다."""

import pandas as pd
import pytest

from core.compare import (
    KIND_MONTH,
    KIND_PICK_YEAR,
    KIND_QUARTER,
    KIND_YEAR,
    NO_DATA_TEXT,
    available_kinds,
    change_rate,
    comparable_years,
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
    assert available_kinds(DATA, 2026, 5) == {
        KIND_MONTH: True, KIND_QUARTER: True, KIND_YEAR: False, KIND_PICK_YEAR: False
    }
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


MULTI_YEAR = pd.DataFrame(
    [
        ("2024-02-10", "국민연금", 100),
        ("2024-06-10", "국민연금", 999),  # 기준월(5월) 이후 → 비교에서 빠짐
        ("2023-08-01", "국민연금", 50),  # 2023년은 1~5월 데이터가 없음 → 고를 수 없음
        ("2025-03-03", "국민연금", 300),
        ("2026-01-15", "국민연금", 250),
        ("2026-04-20", "A증권 채권상품", 40),
    ],
    columns=["일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")


def test_연도_선택_가능한_연도():
    assert comparable_years(MULTI_YEAR, 2026, 5) == [2025, 2024]  # 최근 순, 2023 제외
    assert available_kinds(MULTI_YEAR, 2026, 5)[KIND_PICK_YEAR] is True
    assert comparable_years(MULTI_YEAR, 2026, 1) == []  # 1월까지면 어느 해도 데이터 없음


def test_연도_선택_비교_손계산():
    r = compare(MULTI_YEAR, KNOWN, 2026, 5, KIND_PICK_YEAR, target_year=2024)
    assert r.period_text == "2024년 1~5월 vs 2026년 1~5월"
    total = r.summary[r.summary["구분"] == "전체"].iloc[0]
    assert [total["비교 대상"], total["이번"], total["증감액"]] == [100, 290, 190]
    assert total["증감률(%)"] == pytest.approx(190.0)


def test_연도_선택_잘못된_입력():
    assert compare(MULTI_YEAR, KNOWN, 2026, 5, KIND_PICK_YEAR) is None  # 연도 안 고름
    assert compare(MULTI_YEAR, KNOWN, 2026, 5, KIND_PICK_YEAR, target_year=2026) is None
    with pytest.raises(ValueError):
        periods(KIND_PICK_YEAR, 2026, 5, 2027)


def test_연도별_월_추이_손계산():
    from core.compare import yearly_monthly_totals

    result = yearly_monthly_totals(MULTI_YEAR, 2026, 5)
    assert list(result) == [2023, 2024, 2025, 2026]  # 첫 데이터 연도 ~ 기준연도, 오래된 순
    N = None
    assert result[2023] == [N] * 7 + [50, 0, 0, 0, 0]  # 첫 데이터(2023-08) 이전 달은 빈칸
    assert result[2024] == [0, 100, 0, 0, 0, 999, 0, 0, 0, 0, 0, 0]  # 지난 해는 12월까지
    assert result[2026] == [250, 0, 0, 40, 0] + [N] * 7  # 기준월 이후 빈칸


def test_연도별_월_추이_기준연도_이후_제외():
    from core.compare import yearly_monthly_totals

    assert list(yearly_monthly_totals(MULTI_YEAR, 2025, 12)) == [2023, 2024, 2025]
    assert yearly_monthly_totals(MULTI_YEAR.iloc[0:0], 2026, 5) == {}


def test_증감률():
    assert change_rate(0, 10) is None
    assert change_rate(200, 250) == pytest.approx(25.0)
    assert change_rate(-100, -50) == pytest.approx(50.0)  # 음수 기준은 절대값으로 나눔


def test_코멘트_전월_반대방향이_상쇄():
    from core.compare import comment_lines

    # 4월 → 5월: 기관 200→10(-190), 리테일 0→70(+70), 전체 200→80(-120)
    assert comment_lines(DATA, KNOWN, 2026, 5, KIND_MONTH) == [
        "2026년 4월 대비 2026년 5월 전체 실적은 120(-60.0%) 감소했습니다 (200 → 80).",
        "기관 실적이 190(-95.0%) 줄어 다른 부문의 증가분을 상쇄하고 전체 감소를 이끈 주요 요인입니다.",
        "그중 기관별로는 국민연금 실적이 190(-95.0%) 줄어 가장 컸습니다.",
        "반대로 리테일 실적은 70(비교 대상 0) 늘었습니다.",
    ]


def test_코멘트_전분기_주요_요인_비중():
    from core.compare import comment_lines

    # 1분기 → 4~5월: 기관 150→210(+60), 리테일 20→70(+50), 해외기관 30→0(-30), 전체 +80
    lines = comment_lines(DATA, KNOWN, 2026, 5, KIND_QUARTER)
    assert lines[0] == "2026년 1분기 대비 2026년 2분기 (진행 중) 전체 실적은 80(+40.0%) 증가했습니다 (200 → 280)."
    assert lines[1] == "기관 실적이 60(+40.0%) 늘어 전체 증가분의 75.0%를 차지한 것이 주요 요인입니다."
    assert lines[2] == "그중 기관별로는 국민연금 실적이 60(+40.0%) 늘어 가장 컸습니다."
    assert lines[3] == "반대로 해외기관 실적은 30(-100.0%) 줄었습니다."


def test_코멘트_연도_선택은_분기별_성격():
    from core.compare import comment_lines, segments

    # 2024년 vs 2026년 1~5월: 1분기 기관 100→250(+150), 2분기(4~5월) 리테일 0→40(+40), 전체 +190
    parts = {s.label: (s.previous, s.current) for s in segments(MULTI_YEAR, KNOWN, 2026, 5, KIND_PICK_YEAR, 2024)}
    assert parts["1분기 기관"] == (100, 250)
    assert parts["2분기(4~5월) 리테일"] == (0, 40)  # 2024년 6월(999)은 빠짐
    lines = comment_lines(MULTI_YEAR, KNOWN, 2026, 5, KIND_PICK_YEAR, 2024)
    assert lines[1] == "1분기 기관 실적이 150(+150.0%) 늘어 전체 증가분의 78.9%를 차지한 것이 주요 요인입니다."
    assert lines[2] == "그중 기관별로는 국민연금 실적이 150(+150.0%) 늘어 가장 컸습니다."  # 1분기 기관 안에서
    assert len(lines) == 3  # 반대 방향 부문 없음


def test_코멘트_변동_없음과_비교_불가():
    from core.compare import comment_lines

    data = pd.DataFrame(
        {"일자": pd.to_datetime(["2026-01-05", "2026-02-05"]), "기관명": ["국민연금"] * 2, "수익": [100, 100]}
    )
    assert comment_lines(data, KNOWN, 2026, 2, KIND_MONTH) == [
        "2026년 1월 대비 2026년 2월 전체 실적은 변동이 없습니다 (100 → 100)."
    ]
    assert comment_lines(DATA, KNOWN, 2026, 5, KIND_YEAR) is None


INSTS = pd.DataFrame(
    [
        ("2026-04-02", "국민연금", 100),
        ("2026-04-03", "Alpha Capital", 50),
        ("2026-04-04", "Beta Capital", 80),
        ("2026-05-02", "국민연금", 160),
        ("2026-05-03", "Alpha Capital", 20),
        ("2026-05-04", "Gamma Capital", 30),
        ("2026-05-05", "Beta Capital", 80),
    ],
    columns=["일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")


def test_기관별_증감_상위_손계산():
    from core.compare import top_institution_changes

    up, down = top_institution_changes(INSTS, KNOWN, 2026, 5, KIND_MONTH)
    # 국민연금 100→160(+60), Gamma 0→30(+30, 증감률 계산 불가), Alpha 50→20(-30), Beta 변동 없음(목록 제외)
    assert list(up["기관명"]) == ["국민연금", "Gamma Capital"]
    assert list(up.iloc[0][["비교 대상", "이번", "증감액"]]) == [100, 160, 60]
    assert up.iloc[0]["증감률(%)"] == pytest.approx(60.0)
    assert up.iloc[1]["증감률(%)"] is None
    assert list(down["기관명"]) == ["Alpha Capital"]
    assert down.iloc[0]["증감액"] == -30
    assert top_institution_changes(DATA, KNOWN, 2026, 5, KIND_YEAR) is None


def test_기관별_증감_상위_개수_제한():
    from core.compare import top_institution_changes

    up, down = top_institution_changes(INSTS, KNOWN, 2026, 5, KIND_MONTH, n=1)
    assert list(up["기관명"]) == ["국민연금"] and len(down) == 1
