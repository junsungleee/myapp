"""샘플 파일 대조: core 계산 결과를, pandas·core를 쓰지 않은 단순 계산(손계산 대용)과 비교한다.

단순 계산의 가정
- 일자가 날짜가 아니거나 수익이 숫자가 아닌 줄은 뺀다.
- 일자·기관명·수익이 같은 줄은 처음 것만 남긴다. (F2 기본값)
- 기관성격은 이름 끝·영문 여부로 직접 판단, 그 외는 '기관'. (DB 비어 있음, AI 실패 시 기본값)
- 기준: 2026년 11월
"""

from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from core.duplicates import apply_exclusions, default_excluded, find_duplicate_groups
from core.loader import load_daily_file
from core.report import build_report, validate

SAMPLE = Path(__file__).parent / "fixtures" / "sample_daily.xlsx"
YEAR, MONTH = 2026, 11


def _category(name: str) -> str:
    if name.endswith("신탁"):
        return "커스터디"
    if name.endswith("채권상품"):
        return "리테일"
    if name.endswith("FICC"):
        return "기관"
    has_hangul = any("가" <= ch <= "힣" for ch in name)
    has_alpha = any(ch.isascii() and ch.isalpha() for ch in name)
    return "해외기관" if (not has_hangul and has_alpha) else "기관"


def _plain_totals():
    ws = load_workbook(SAMPLE, read_only=True).active
    seen = set()
    by_cat_month: dict[tuple[str, int], float] = {}
    institutions = set()
    for day, name, _bond, amount, _note in ws.iter_rows(min_row=2, values_only=True):
        if not isinstance(day, (date, datetime)) or not isinstance(amount, (int, float)):
            continue
        key = (day, name, amount)
        if key in seen:
            continue
        seen.add(key)
        if day.year != YEAR or day.month > MONTH:
            continue
        institutions.add(name)
        k = (_category(name), day.month)
        by_cat_month[k] = by_cat_month.get(k, 0) + amount
    return by_cat_month, institutions


@pytest.mark.skipif(not SAMPLE.exists(), reason="샘플 파일 없음 (make_sample.py 실행)")
def test_샘플_합계_대조():
    loaded = load_daily_file(str(SAMPLE))
    assert loaded.bad_rows and len(loaded.bad_rows) == 2

    groups = find_duplicate_groups(loaded.data)
    data = apply_exclusions(loaded.data, default_excluded(groups))
    report = build_report(data, {}, YEAR, MONTH)

    expected, institutions = _plain_totals()
    for cat in ["리테일", "기관", "해외기관", "커스터디"]:
        sub = report[report["기관명"] == f"{cat} 소계"].iloc[0]
        for m in range(1, MONTH + 1):
            assert sub[f"{m}월"] == pytest.approx(expected.get((cat, m), 0), abs=1e-6), (cat, m)

    total = report[report["기관명"] == "전체 합계"].iloc[0]
    assert total["합계"] == pytest.approx(sum(expected.values()), abs=1e-6)
    assert validate(data, report, YEAR, MONTH).passed
    assert validate(data, report, YEAR, MONTH).report_count == len(institutions)


@pytest.mark.skipif(not SAMPLE.exists(), reason="샘플 파일 없음 (make_sample.py 실행)")
def test_샘플_비교_대조():
    """F8: 전월(10월 vs 11월)·전분기(3분기 vs 10~11월)를 단순 계산과 비교. 전년도는 데이터 없음."""
    from core.compare import KIND_MONTH, KIND_QUARTER, KIND_YEAR, compare

    loaded = load_daily_file(str(SAMPLE))
    data = apply_exclusions(loaded.data, default_excluded(find_duplicate_groups(loaded.data)))
    expected, _ = _plain_totals()

    def plain(cat, months):
        if cat == "전체":
            return sum(v for (c, m), v in expected.items() if m in months)
        return sum(expected.get((cat, m), 0) for m in months)

    for kind, prev_months, cur_months in ((KIND_MONTH, [10], [11]), (KIND_QUARTER, [7, 8, 9], [10, 11])):
        result = compare(data, {}, YEAR, MONTH, kind)
        for _, row in result.summary.iterrows():
            assert row["비교 대상"] == pytest.approx(plain(row["구분"], prev_months), abs=1e-6), (kind, row["구분"])
            assert row["이번"] == pytest.approx(plain(row["구분"], cur_months), abs=1e-6), (kind, row["구분"])
    assert compare(data, {}, YEAR, MONTH, KIND_YEAR) is None
