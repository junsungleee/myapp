"""F8 전월·전분기·전년도 대비 비교.

| 버튼 | 이번 값 | 비교 대상 |
|---|---|---|
| 전월 대비 | 기준월 | 직전 월 (1월이면 전년 12월) |
| 전분기 대비 | 기준월이 속한 분기의 1일~기준월 말 | 직전 분기 전체 |
| 전년도 대비 | 올해 1월~기준월 | 작년 1월~같은 월 |
| 연도 선택 비교 | 올해 1월~기준월 | 고른 연도의 1월~같은 월 |

- 진행 중인 분기(기준월이 분기 마지막 달이 아님)는 "(진행 중)"으로 표시한다.
- 비교 대상 기간에 데이터가 없으면 그 비교는 할 수 없다(버튼 비활성).
- 데이터는 중복 제외 후 데이터. 금액은 원본 숫자를 그대로 더한다.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from core.classify import REPORT_ORDER, classify
from core.report import amount_sum

KIND_MONTH = "전월 대비"
KIND_QUARTER = "전분기 대비"
KIND_YEAR = "전년도 대비"
KIND_PICK_YEAR = "연도 선택 비교"
KINDS = [KIND_MONTH, KIND_QUARTER, KIND_YEAR, KIND_PICK_YEAR]

TOTAL = "전체"
GROUPS = list(REPORT_ORDER) + [TOTAL]  # 그래프 x축·요약 표 순서
NO_DATA_TEXT = "비교할 이전 기간 데이터가 없습니다"
SUMMARY_COLUMNS = ["구분", "비교 대상", "이번", "증감액", "증감률(%)"]


@dataclass(frozen=True)
class Period:
    """월 단위 기간 (시작 월 ~ 끝 월, 양 끝 포함)."""

    start: tuple[int, int]  # (연, 월)
    end: tuple[int, int]
    label: str


def _month_index(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = _month_index(year, month) + delta
    return idx // 12, idx % 12 + 1


def _year_to_date(target_year: int, month: int) -> Period:
    return Period((target_year, 1), (target_year, month), f"{target_year}년 1~{month}월")


def periods(kind: str, year: int, month: int, target_year: int | None = None) -> tuple[Period, Period]:
    """(비교 대상, 이번) 기간. 연도 선택 비교는 target_year(비교할 연도)가 필요하다."""
    if kind == KIND_PICK_YEAR:
        if target_year is None or target_year >= year:
            raise ValueError("비교할 연도는 기준연도보다 이전이어야 합니다")
        return _year_to_date(target_year, month), _year_to_date(year, month)
    if kind == KIND_MONTH:
        py, pm = _shift_month(year, month, -1)
        return (
            Period((py, pm), (py, pm), f"{py}년 {pm}월"),
            Period((year, month), (year, month), f"{year}년 {month}월"),
        )
    if kind == KIND_QUARTER:
        q = (month - 1) // 3 + 1
        q_start = 3 * q - 2
        in_progress = month != 3 * q
        py, pq = (year, q - 1) if q > 1 else (year - 1, 4)
        current_label = f"{year}년 {q}분기" + (" (진행 중)" if in_progress else "")
        return (
            Period((py, 3 * pq - 2), (py, 3 * pq), f"{py}년 {pq}분기"),
            Period((year, q_start), (year, month), current_label),
        )
    if kind == KIND_YEAR:
        return _year_to_date(year - 1, month), _year_to_date(year, month)
    raise ValueError(f"알 수 없는 비교 종류: {kind}")


def _in_period(data: pd.DataFrame, period: Period) -> pd.DataFrame:
    idx = data["일자"].dt.year * 12 + (data["일자"].dt.month - 1)
    return data[(idx >= _month_index(*period.start)) & (idx <= _month_index(*period.end))]


def has_data(data: pd.DataFrame, period: Period) -> bool:
    return not _in_period(data, period).empty


def comparable_years(data: pd.DataFrame, year: int, month: int) -> list[int]:
    """연도 선택 비교에 쓸 수 있는 연도: 기준연도 이전이면서 1월~기준월에 데이터가 있는 연도 (최근 순)."""
    years = sorted({int(y) for y in data["일자"].dt.year.unique() if y < year}, reverse=True)
    return [y for y in years if has_data(data, _year_to_date(y, month))]


def available_kinds(data: pd.DataFrame, year: int, month: int) -> dict[str, bool]:
    """비교 종류별로 비교 대상 기간에 데이터가 있는지."""
    result = {kind: has_data(data, periods(kind, year, month)[0]) for kind in KINDS if kind != KIND_PICK_YEAR}
    result[KIND_PICK_YEAR] = bool(comparable_years(data, year, month))
    return result


def group_totals(data: pd.DataFrame, known: dict[str, str], period: Period) -> dict[str, object]:
    """기간 안의 성격별 수익 합계와 전체 합계. 실적이 없는 성격은 0."""
    part = _in_period(data, period)
    categories = {name: classify(name, known) for name in part["기관명"].unique()}
    by_cat = part["기관명"].map(categories)
    totals = {cat: amount_sum(part.loc[by_cat == cat, "수익"]) for cat in REPORT_ORDER}
    totals[TOTAL] = amount_sum(part["수익"])
    return totals


def yearly_monthly_totals(data: pd.DataFrame, year: int, month: int) -> dict[int, list]:
    """연도별 월 실적 추이: {연도: [1월 … 12월 전체 수익]} (기준연도까지, 오래된 연도부터).

    - 기준연도의 기준월 이후 달, 파일의 첫 데이터보다 앞선 달은 None(선을 그리지 않음).
    - 그 외 실적이 없는 달은 0.
    """
    if data.empty:
        return {}
    first = data["일자"].min()
    first_idx = _month_index(first.year, first.month)
    sums = {
        (int(y), int(m)): amount_sum(group["수익"])
        for (y, m), group in data.groupby([data["일자"].dt.year, data["일자"].dt.month])
    }
    result = {}
    for y in range(first.year, year + 1):
        row = []
        for m in range(1, 13):
            idx = _month_index(y, m)
            if idx < first_idx or idx > _month_index(year, month):
                row.append(None)
            else:
                row.append(sums.get((y, m), 0))
        result[y] = row
    return result


def change_rate(previous, current) -> float | None:
    """증감률(%). 비교 대상이 0이면 계산할 수 없으므로 None."""
    if previous == 0:
        return None
    return (float(current) - float(previous)) / abs(float(previous)) * 100


@dataclass
class Comparison:
    kind: str
    previous: Period
    current: Period
    summary: pd.DataFrame  # 열: SUMMARY_COLUMNS, 행: GROUPS 순서

    @property
    def period_text(self) -> str:
        return f"{self.previous.label} vs {self.current.label}"


def compare(
    data: pd.DataFrame,
    known: dict[str, str],
    year: int,
    month: int,
    kind: str,
    target_year: int | None = None,
) -> Comparison | None:
    """비교 결과. 비교 대상 기간에 데이터가 없으면(연도 선택 비교는 연도를 고르지 않았으면) None."""
    if kind == KIND_PICK_YEAR and (target_year is None or target_year >= year):
        return None
    previous, current = periods(kind, year, month, target_year)
    if not has_data(data, previous):
        return None
    prev_totals = group_totals(data, known, previous)
    cur_totals = group_totals(data, known, current)
    rows = []
    for group in GROUPS:
        p, c = prev_totals[group], cur_totals[group]
        rows.append(
            {
                "구분": group,
                "비교 대상": p,
                "이번": c,
                "증감액": amount_sum([c, -p]),
                "증감률(%)": change_rate(p, c),
            }
        )
    summary = pd.DataFrame(rows, columns=SUMMARY_COLUMNS, dtype=object)
    return Comparison(kind=kind, previous=previous, current=current, summary=summary)
