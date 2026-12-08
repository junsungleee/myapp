"""F11 기관 분석: 신규·이탈 기관, 집중도 (전년 동기 대비, 규칙 기반).

- 비교 기간: 올해 1월~기준월 vs 작년 1월~같은 월
- 신규: 올해 기간에 실적 줄이 있고 작년 기간에 없는 기관. 이탈: 그 반대. 각각 금액 큰 순(같으면 기관명 순)
- 집중도: 기간 누계에서 상위 1·3·5개 기관이 차지하는 비중(%)
- 금액은 원본 숫자 그대로. 비율은 계산값 그대로 두고 표시만 소수 첫째 자리.
"""

from __future__ import annotations

import pandas as pd

from core.classify import classify
from core.compare import Period, has_data, institution_totals
from core.report import amount_sum

TOP_SHARES = (1, 3, 5)
NEW_LOST_COLUMNS = ["기관명", "기관성격", "금액"]
SHARE_COLUMNS = ["구분", "올해", "작년", "차이(%p)"]


def ytd_periods(year: int, month: int) -> tuple[Period, Period]:
    """(작년 1월~같은 월, 올해 1월~기준월)."""
    label = f"1~{month}월" if month > 1 else "1월"
    return (
        Period((year - 1, 1), (year - 1, month), f"{year - 1}년 {label}"),
        Period((year, 1), (year, month), f"{year}년 {label}"),
    )


def _rows(totals: dict, names, known: dict[str, str]) -> pd.DataFrame:
    rows = sorted(((n, classify(n, known), totals[n]) for n in names), key=lambda r: (-float(r[2]), r[0]))
    return pd.DataFrame(rows, columns=NEW_LOST_COLUMNS, dtype=object)


def new_and_lost(
    data: pd.DataFrame, known: dict[str, str], year: int, month: int
) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(신규 기관, 이탈 기관). 금액은 신규는 올해, 이탈은 작년 기간 합계. 작년 기간 데이터가 없으면 None."""
    previous, current = ytd_periods(year, month)
    if not has_data(data, previous):
        return None
    prev, cur = institution_totals(data, previous), institution_totals(data, current)
    return _rows(cur, set(cur) - set(prev), known), _rows(prev, set(prev) - set(cur), known)


def _share(totals: dict, n: int) -> float | None:
    total = amount_sum(totals.values())
    if total == 0:
        return None
    top = sorted((float(v) for v in totals.values()), reverse=True)[:n]
    return sum(top) / float(total) * 100


def concentration(data: pd.DataFrame, year: int, month: int) -> pd.DataFrame:
    """상위 1·3·5개 기관 비중(%): 올해, 작년(데이터 없으면 None), 차이(%p)."""
    previous, current = ytd_periods(year, month)
    prev, cur = institution_totals(data, previous), institution_totals(data, current)
    rows = []
    for n in TOP_SHARES:
        this, last = _share(cur, n), _share(prev, n) if prev else None
        diff = None if this is None or last is None else this - last
        rows.append([f"상위 {n}개 기관", this, last, diff])
    return pd.DataFrame(rows, columns=SHARE_COLUMNS, dtype=object)
