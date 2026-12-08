"""F5 월간보고 표 생성, F6 누락 검증.

F5
- 집계 대상: 기준연도 1월~기준월, 중복 제외 후 데이터.
- 열: 기관명 | 기관성격 | 1월 … 12월 | 1분기 … 4분기 | 합계
  - 기준월 이후의 달은 빈칸(None). 기준월까지의 달 중 실적이 없는 칸은 0. (결정 기록)
  - 분기는 해당 월들의 합. 기준월 이후로만 이루어진 분기는 빈칸.
- 행: 기관 1개당 1줄. 성격 묶음 순서 리테일 → 기관 → 해외기관 → 커스터디,
  묶음 안에서는 합계가 큰 순서. 각 묶음 끝에 "○○ 소계", 맨 끝에 "전체 합계".
- 금액은 원본 숫자를 그대로 더한다. 반올림·단위 변환 없음.

F6
1. 원본(중복 제외, 집계 대상 기간) 수익 합계 = 보고표 "전체 합계"의 합계 값
2. 원본(중복 제외, 집계 대상 기간)의 고유 기관 수 = 보고표의 기관 줄 수 (결정 기록)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal

import pandas as pd

from core.classify import REPORT_ORDER, classify

MONTH_COLS = [f"{m}월" for m in range(1, 13)]
QUARTER_COLS = [f"{q}분기" for q in range(1, 5)]
AMOUNT_COLS = MONTH_COLS + QUARTER_COLS + ["합계"]
REPORT_COLUMNS = ["기관명", "기관성격"] + AMOUNT_COLS

ROW_TYPE = "행구분"  # 화면·엑셀에는 보이지 않는 내부 열
ROW_INSTITUTION = "기관"
ROW_SUBTOTAL = "소계"
ROW_TOTAL = "합계"
TOTAL_LABEL = "전체 합계"


def _py(value):
    """numpy 숫자를 파이썬 숫자로 (값은 그대로)."""
    return value.item() if hasattr(value, "item") else value


def amount_sum(values) -> int | float:
    """금액 합계. 정수끼리는 정수로, 소수가 섞이면 입력된 자릿수 그대로 십진 덧셈을 한다.

    (부동소수점 누적 오차로 1234.89가 1234.8899999처럼 되는 것을 막는다. 반올림은 하지 않는다.)
    """
    nums = [_py(v) for v in values if v is not None]
    if all(isinstance(v, int) or (isinstance(v, float) and v.is_integer()) for v in nums):
        total = sum(int(v) for v in nums)
        return total
    return float(sum((Decimal(repr(float(v))) for v in nums), Decimal(0)))


def filter_period(data: pd.DataFrame, year: int, month: int) -> pd.DataFrame:
    """기준연도 1월 ~ 기준월 데이터."""
    dates = data["일자"]
    return data[(dates.dt.year == year) & (dates.dt.month <= month)]


def _amount_row(month_values: dict[int, object], base_month: int) -> dict:
    row = {}
    for m in range(1, 13):
        row[f"{m}월"] = month_values.get(m, 0) if m <= base_month else None
    for q in range(1, 5):
        months = [m for m in range(3 * q - 2, 3 * q + 1) if m <= base_month]
        row[f"{q}분기"] = amount_sum(row[f"{m}월"] for m in months) if months else None
    row["합계"] = amount_sum(row[f"{m}월"] for m in range(1, base_month + 1))
    return row


def _sum_rows(rows: list[dict], base_month: int) -> dict:
    result = {}
    for col in AMOUNT_COLS:
        values = [r[col] for r in rows]
        is_blank = (col in MONTH_COLS and MONTH_COLS.index(col) + 1 > base_month) or (
            col in QUARTER_COLS and 3 * (QUARTER_COLS.index(col) + 1) - 2 > base_month
        )
        result[col] = None if is_blank else amount_sum(values)
    return result


def build_report(data: pd.DataFrame, known: dict[str, str], year: int, month: int) -> pd.DataFrame:
    """월간보고 표. data는 중복 제외 후 데이터, known은 기관 목록(DB)."""
    period = filter_period(data, year, month)
    by_inst: dict[str, dict[int, object]] = {}
    for (name, m), group in period.groupby([period["기관명"], period["일자"].dt.month]):
        by_inst.setdefault(name, {})[int(m)] = amount_sum(group["수익"])

    inst_rows = []
    for name, month_values in by_inst.items():
        row = {ROW_TYPE: ROW_INSTITUTION, "기관명": name, "기관성격": classify(name, known)}
        row.update(_amount_row(month_values, month))
        inst_rows.append(row)

    rows = []
    for category in REPORT_ORDER:
        group = [r for r in inst_rows if r["기관성격"] == category]
        group.sort(key=lambda r: (-r["합계"], r["기관명"]))
        rows.extend(group)
        subtotal = {ROW_TYPE: ROW_SUBTOTAL, "기관명": f"{category} 소계", "기관성격": ""}
        subtotal.update(_sum_rows(group, month))
        rows.append(subtotal)

    total = {ROW_TYPE: ROW_TOTAL, "기관명": TOTAL_LABEL, "기관성격": ""}
    total.update(_sum_rows(inst_rows, month))
    rows.append(total)

    return pd.DataFrame(rows, columns=[ROW_TYPE] + REPORT_COLUMNS, dtype=object)


def visible_table(report: pd.DataFrame) -> pd.DataFrame:
    """화면·엑셀에 보여 줄 열만."""
    return report[REPORT_COLUMNS]


@dataclass
class Validation:
    source_total: object
    report_total: object
    source_count: int
    report_count: int
    missing_names: list[str] = field(default_factory=list)

    @property
    def total_ok(self) -> bool:
        return math.isclose(float(self.source_total), float(self.report_total), rel_tol=0, abs_tol=1e-6)

    @property
    def count_ok(self) -> bool:
        return self.source_count == self.report_count and not self.missing_names

    @property
    def passed(self) -> bool:
        return self.total_ok and self.count_ok

    @property
    def difference(self):
        return self.source_total - self.report_total


def validate(data: pd.DataFrame, report: pd.DataFrame, year: int, month: int) -> Validation:
    """F6 누락 검증. data는 중복 제외 후 데이터."""
    period = filter_period(data, year, month)
    source_total = amount_sum(period["수익"])
    total_rows = report[report[ROW_TYPE] == ROW_TOTAL]
    report_total = total_rows["합계"].iloc[0] if not total_rows.empty else 0

    source_names = set(period["기관명"])
    inst = report[report[ROW_TYPE] == ROW_INSTITUTION]
    report_names = set(inst["기관명"])
    return Validation(
        source_total=source_total,
        report_total=report_total,
        source_count=len(source_names),
        report_count=len(inst),
        missing_names=sorted(source_names - report_names),
    )
