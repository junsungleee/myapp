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


INST_COLUMNS = ["기관명", "기관성격", "비교 대상", "이번", "증감액", "증감률(%)"]
TOP_INST = 5


def institution_totals(data: pd.DataFrame, period: Period) -> dict[str, object]:
    """기간 안의 기관별 수익 합계 (실적 줄이 있는 기관만)."""
    part = _in_period(data, period)
    return {name: amount_sum(group["수익"]) for name, group in part.groupby("기관명", sort=True)}


def institution_changes(
    data: pd.DataFrame, known: dict[str, str], previous: Period, current: Period, category: str | None = None
) -> pd.DataFrame:
    """기관별 비교 대상·이번·증감액·증감률 (F11). category를 주면 그 성격의 기관만. 한쪽에만 있으면 다른 쪽은 0."""
    prev, cur = institution_totals(data, previous), institution_totals(data, current)
    rows = []
    for name in sorted(set(prev) | set(cur)):
        cat = classify(name, known)
        if category is not None and cat != category:
            continue
        p, c = prev.get(name, 0), cur.get(name, 0)
        rows.append([name, cat, p, c, amount_sum([c, -p]), change_rate(p, c)])
    return pd.DataFrame(rows, columns=INST_COLUMNS, dtype=object)


def top_institution_changes(
    data: pd.DataFrame,
    known: dict[str, str],
    year: int,
    month: int,
    kind: str,
    target_year: int | None = None,
    n: int = TOP_INST,
) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """기관별 증감 상위 (증가 상위 n, 감소 상위 n). 같은 금액이면 기관명 순. 비교할 수 없으면 None."""
    if compare(data, known, year, month, kind, target_year) is None:
        return None
    previous, current = periods(kind, year, month, target_year)
    table = institution_changes(data, known, previous, current)
    change = table["증감액"].map(float)
    up = table[change > 0].assign(_k=-change[change > 0]).sort_values(["_k", "기관명"]).drop(columns="_k")
    down = table[change < 0].assign(_k=change[change < 0]).sort_values(["_k", "기관명"]).drop(columns="_k")
    return up.head(n).reset_index(drop=True), down.head(n).reset_index(drop=True)


@dataclass
class Segment:
    """코멘트에서 주요 요인을 찾는 부문 하나 (예: "3분기 리테일")."""

    label: str
    previous: object
    current: object
    category: str | None = None  # 기관 단위로 더 들어가 볼 때 (F11)
    previous_period: Period | None = None
    current_period: Period | None = None

    @property
    def change(self):
        return amount_sum([self.current, -self.previous])

    @property
    def rate(self) -> float | None:
        return change_rate(self.previous, self.current)


def _quarter_label(q: int, month: int) -> str:
    start, end = 3 * q - 2, min(3 * q, month)
    if end == 3 * q:
        return f"{q}분기"
    return f"{q}분기({start}월)" if start == end else f"{q}분기({start}~{end}월)"


def segments(
    data: pd.DataFrame, known: dict[str, str], year: int, month: int, kind: str, target_year: int | None = None
) -> list[Segment]:
    """부문별 비교 대상·이번 값.

    - 전월·전분기 대비: 성격별
    - 전년도·연도 선택 비교: 분기×성격. 기준월이 분기 중간이면 그 분기는 두 해 모두 같은 달까지만.
    """
    previous, current = periods(kind, year, month, target_year)
    if kind not in (KIND_YEAR, KIND_PICK_YEAR):
        p, c = group_totals(data, known, previous), group_totals(data, known, current)
        return [Segment(cat, p[cat], c[cat], cat, previous, current) for cat in REPORT_ORDER]

    prev_year = previous.start[0]
    result = []
    for q in range(1, (month - 1) // 3 + 2):
        start, end = 3 * q - 2, min(3 * q, month)
        prev_q = Period((prev_year, start), (prev_year, end), "")
        cur_q = Period((year, start), (year, end), "")
        p, c = group_totals(data, known, prev_q), group_totals(data, known, cur_q)
        label = _quarter_label(q, month)
        result.extend(Segment(f"{label} {cat}", p[cat], c[cat], cat, prev_q, cur_q) for cat in REPORT_ORDER)
    return result


def _num(value) -> str:
    """문장 속 금액: 천 단위 쉼표만 (반올림·단위 변환 없음)."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value:,}"


def _rate_text(rate: float | None) -> str:
    return "비교 대상 0" if rate is None else f"{rate:+.1f}%"


def _sign(value) -> int:
    return (value > 0) - (value < 0)


def _lead_institution(data: pd.DataFrame, known: dict[str, str], segment: Segment):
    """부문 안에서 부문 증감과 같은 방향으로 가장 크게 변한 기관 한 줄 (F11). 없으면 None."""
    if segment.category is None:
        return None
    table = institution_changes(data, known, segment.previous_period, segment.current_period, segment.category)
    sign = _sign(segment.change)
    same = table[table["증감액"].map(_sign) == sign]
    if same.empty:
        return None
    order = same.assign(_k=-same["증감액"].map(lambda v: abs(float(v)))).sort_values(["_k", "기관명"])
    return order.iloc[0]


def comment_lines(
    data: pd.DataFrame, known: dict[str, str], year: int, month: int, kind: str, target_year: int | None = None
) -> list[str] | None:
    """자동 분석 코멘트 (규칙 기반, AI 없음). 비교할 수 없으면 None.

    1) 전체 증감 2) 같은 방향으로 가장 크게 변한 부문(주요 요인)과 전체 증감에서 차지하는 비율
    3) 반대 방향으로 가장 크게 변한 부문 (있을 때만)
    """
    result = compare(data, known, year, month, kind, target_year)
    if result is None:
        return None
    total = result.summary[result.summary["구분"] == TOTAL].iloc[0]
    diff = total["증감액"]
    head = f"{result.previous.label} 대비 {result.current.label} 전체 실적은"
    flow = f"({_num(total['비교 대상'])} → {_num(total['이번'])})"
    if diff == 0:
        return [f"{head} 변동이 없습니다 {flow}."]

    up = diff > 0
    word = "증가" if up else "감소"
    lines = [f"{head} {_num(abs(diff))}({_rate_text(total['증감률(%)'])}) {word}했습니다 {flow}."]

    parts = segments(data, known, year, month, kind, target_year)
    same = [s for s in parts if _sign(s.change) == _sign(diff)]
    other = [s for s in parts if _sign(s.change) == -_sign(diff)]
    top = max(same, key=lambda s: abs(s.change))  # 부문 합 = 전체이므로 같은 방향 부문은 항상 있다
    moved = "늘어" if up else "줄어"
    share = float(top.change) / float(diff) * 100
    if share <= 100:
        lines.append(
            f"{top.label} 실적이 {_num(abs(top.change))}({_rate_text(top.rate)}) {moved} "
            f"전체 {word}분의 {share:.1f}%를 차지한 것이 주요 요인입니다."
        )
    else:
        opposite = "감소" if up else "증가"
        lines.append(
            f"{top.label} 실적이 {_num(abs(top.change))}({_rate_text(top.rate)}) {moved} "
            f"다른 부문의 {opposite}분을 상쇄하고 전체 {word}를 이끈 주요 요인입니다."
        )
    lead = _lead_institution(data, known, top)
    if lead is not None:
        lines.append(
            f"그중 기관별로는 {lead['기관명']} 실적이 {_num(abs(lead['증감액']))}({_rate_text(lead['증감률(%)'])}) "
            f"{moved} 가장 컸습니다."
        )
    if other:
        low = max(other, key=lambda s: abs(s.change))
        back = "줄었습니다" if up else "늘었습니다"
        lines.append(f"반대로 {low.label} 실적은 {_num(abs(low.change))}({_rate_text(low.rate)}) {back}.")
    return lines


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
