"""F5 보고표·F6 검증 테스트. 기대값은 손으로 계산한 값이다."""

import pandas as pd

from core.report import ROW_TYPE, build_report, validate, visible_table

KNOWN = {"국민연금": "기관"}  # 나머지는 규칙으로 분류됨

DATA = pd.DataFrame(
    [
        (2, "2026-01-10", "국민연금", 100),
        (3, "2026-01-20", "국민연금", 50),
        (4, "2026-03-05", "국민연금", 200),
        (5, "2026-05-31", "국민연금", 10),
        (6, "2026-02-14", "C자산운용 FICC", 300),
        (7, "2026-04-01", "A증권 채권상품", 70),
        (8, "2026-01-02", "Alpha Capital", 5),
        (9, "2026-06-01", "국민연금", 999),  # 기준월(5월) 이후 → 제외
        (10, "2025-12-31", "국민연금", 1000),  # 작년 → 제외
    ],
    columns=["줄번호", "일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")

N = None  # 빈칸


def _row(report, name):
    return report[report["기관명"] == name].iloc[0]


def test_행_순서와_소계():
    report = build_report(DATA, KNOWN, 2026, 5)
    assert list(report["기관명"]) == [
        "A증권 채권상품", "리테일 소계",
        "국민연금", "C자산운용 FICC", "기관 소계",
        "Alpha Capital", "해외기관 소계",
        "커스터디 소계",
        "전체 합계",
    ]
    assert list(report[ROW_TYPE]) == ["기관", "소계", "기관", "기관", "소계", "기관", "소계", "소계", "합계"]


def test_기관_줄_손계산():
    report = build_report(DATA, KNOWN, 2026, 5)
    r = _row(report, "국민연금")
    months = [r[f"{m}월"] for m in range(1, 13)]
    assert months == [150, 0, 200, 0, 10, N, N, N, N, N, N, N]  # 실적 없는 달은 0, 기준월 이후는 빈칸
    assert [r["1분기"], r["2분기"], r["3분기"], r["4분기"], r["합계"]] == [350, 10, N, N, 360]
    assert r["기관성격"] == "기관"
    assert _row(report, "A증권 채권상품")["기관성격"] == "리테일"
    assert _row(report, "Alpha Capital")["기관성격"] == "해외기관"


def test_소계_합계_손계산():
    report = build_report(DATA, KNOWN, 2026, 5)
    sub = _row(report, "기관 소계")
    assert [sub[f"{m}월"] for m in range(1, 7)] == [150, 300, 200, 0, 10, N]
    assert [sub["1분기"], sub["2분기"], sub["합계"]] == [650, 10, 660]

    empty = _row(report, "커스터디 소계")
    assert [empty["1월"], empty["5월"], empty["6월"], empty["합계"]] == [0, 0, N, 0]

    total = _row(report, "전체 합계")
    assert [total[f"{m}월"] for m in range(1, 6)] == [155, 300, 200, 70, 10]
    assert [total["1분기"], total["2분기"], total["3분기"], total["합계"]] == [655, 80, N, 735]


def test_소수_금액은_반올림_없음():
    data = DATA.iloc[:1].assign(수익=[1234.5678])
    report = build_report(data, KNOWN, 2026, 1)
    assert _row(report, "국민연금")["합계"] == 1234.5678


def test_소수_합계에_부동소수점_오차_없음():
    from core.report import amount_sum

    assert amount_sum([0.1, 0.2]) == 0.3
    assert amount_sum([8752454333, 1234.89]) == 8752455567.89
    assert amount_sum([1, 2, None]) == 3 and isinstance(amount_sum([1, 2]), int)


def test_보이는_열():
    report = build_report(DATA, KNOWN, 2026, 5)
    assert ROW_TYPE not in visible_table(report).columns


def test_검증_통과():
    report = build_report(DATA, KNOWN, 2026, 5)
    v = validate(DATA, report, 2026, 5)
    assert (v.source_total, v.report_total, v.source_count, v.report_count) == (735, 735, 4, 4)
    assert v.passed


def test_검증_확인필요_누락_기관():
    report = build_report(DATA, KNOWN, 2026, 5)
    broken = report[report["기관명"] != "Alpha Capital"].copy()
    broken.loc[broken["기관명"] == "전체 합계", "합계"] = 730
    v = validate(DATA, broken, 2026, 5)
    assert not v.passed
    assert v.difference == 5
    assert v.missing_names == ["Alpha Capital"]
