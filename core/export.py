"""F7 엑셀 생성.

- 미리보기와 같은 표를 .xlsx로 만든다.
- 파일명: 해외채권_월간실적_YYYY-MM.xlsx
- 소계·합계 줄은 굵게, 숫자는 천 단위 쉼표. 값은 원본 숫자 그대로(반올림 없음).
- 두 번째 시트 "실적 비교": 비교 종류마다 비교 기간, 자동 분석 코멘트, 요약 표, 기관별 증감 상위(F11).
- 세 번째 시트 "기관 분석": 신규·이탈 기관, 집중도 (F11).
"""

from __future__ import annotations

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.compare import INST_COLUMNS, NO_DATA_TEXT, TOTAL
from core.report import REPORT_COLUMNS, ROW_INSTITUTION, ROW_TYPE

COMPARE_SHEET = "실적 비교"
INSTITUTION_SHEET = "기관 분석"
RATE_FORMAT = '+#,##0.0;-#,##0.0;0.0'
SHARE_FORMAT = "#,##0.0"
INT_FORMAT = "#,##0"
DECIMAL_FORMAT = "#,##0.##########"  # 소수가 있는 값만: 자릿수를 자르지 않도록


def export_filename(year: int, month: int) -> str:
    return f"해외채권_월간실적_{year}-{month:02d}.xlsx"


def _number_format(value) -> str:
    if isinstance(value, float) and not value.is_integer():
        return DECIMAL_FORMAT
    return INT_FORMAT


HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
_THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(top=_THIN, bottom=_THIN, left=_THIN, right=_THIN)


def _value(value, rate: bool):
    """엑셀 칸 값: 빈 비율은 "-", 숫자는 그대로."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "-" if rate else None
    if isinstance(value, str):
        return value
    return float(value) if rate else _plain(value)


def _write_table(
    ws, row: int, frame: pd.DataFrame, rate_cols=(), share_cols=(), bold_col: str | None = None, bold_value=None
) -> int:
    """표 하나를 row부터 쓰고 다음 빈 줄 번호를 돌려준다. 첫 열은 글자, 나머지 숫자 열은 쉼표 서식."""
    for col_idx, name in enumerate(frame.columns, start=1):
        cell = ws.cell(row=row, column=col_idx, value=name)
        cell.font, cell.fill, cell.border = HEADER_FONT, HEADER_FILL, BORDER
        cell.alignment = Alignment(horizontal="center")
    row += 1
    for _, item in frame.iterrows():
        bold = bold_col is not None and item[bold_col] == bold_value
        for col_idx, name in enumerate(frame.columns, start=1):
            is_rate = name in rate_cols or name in share_cols
            value = _value(item[name], is_rate)
            cell = ws.cell(row=row, column=col_idx, value=value)
            cell.border = BORDER
            if bold:
                cell.font = Font(bold=True)
            if isinstance(value, str):
                if col_idx > 1 and value == "-":
                    cell.alignment = Alignment(horizontal="right")
            elif value is not None:
                if name in rate_cols:
                    cell.number_format = RATE_FORMAT
                elif name in share_cols:
                    cell.number_format = SHARE_FORMAT
                else:
                    cell.number_format = _number_format(value)
        row += 1
    return row


def _title(ws, row: int, text: str, size: int = 12) -> None:
    ws.cell(row=row, column=1, value=text).font = Font(bold=True, size=size, color="1F3864")


def _write_compare_sheet(wb: Workbook, comparisons: list[tuple], inst_tops: dict | None) -> None:
    """comparisons: (비교 종류, Comparison 또는 None, 코멘트 줄 목록 또는 None) 목록.
    inst_tops: 비교 종류 → (증가 상위, 감소 상위) 기관 표 (F11)."""
    ws = wb.create_sheet(COMPARE_SHEET)
    width = len(INST_COLUMNS)
    row = 1
    for kind, result, lines in comparisons:
        _title(ws, row, kind)
        row += 1
        if result is None:
            ws.cell(row=row, column=1, value=NO_DATA_TEXT)
            row += 2
            continue
        ws.cell(row=row, column=1, value=f"비교 기간: {result.period_text}")
        row += 1
        comment = ws.cell(row=row, column=1, value=" ".join(lines or []))
        comment.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=width)
        ws.row_dimensions[row].height = 64
        row += 1
        row = _write_table(ws, row, result.summary, rate_cols=("증감률(%)",), bold_col="구분", bold_value=TOTAL)
        tops = (inst_tops or {}).get(kind)
        if tops is not None:
            for frame, title in ((tops[0], "기관별 증가 상위 5"), (tops[1], "기관별 감소 상위 5")):
                row += 1
                _title(ws, row, title, size=10)
                row += 1
                if frame.empty:
                    ws.cell(row=row, column=1, value="해당 기관이 없습니다")
                    row += 1
                else:
                    row = _write_table(ws, row, frame, rate_cols=("증감률(%)",))
        row += 1
    ws.column_dimensions["A"].width = 22
    for col_idx in range(2, width + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 18


def _write_institution_sheet(wb: Workbook, analysis: dict) -> None:
    """세 번째 시트 "기관 분석": 신규·이탈 기관, 집중도 (F11).
    analysis: {"기간": "2026년 1~11월 vs 2025년 1~11월", "신규·이탈": (신규, 이탈) 또는 None, "집중도": 표}."""
    ws = wb.create_sheet(INSTITUTION_SHEET)
    row = 1
    _title(ws, row, f"기관 분석 ({analysis['기간']})")
    row += 2
    changes = analysis["신규·이탈"]
    for idx, title in ((0, "신규 기관"), (1, "이탈 기관")):
        _title(ws, row, title if changes is None else f"{title} {len(changes[idx])}곳", size=10)
        row += 1
        if changes is None:
            ws.cell(row=row, column=1, value=NO_DATA_TEXT)
            row += 1
        elif changes[idx].empty:
            ws.cell(row=row, column=1, value="해당 기관이 없습니다")
            row += 1
        else:
            row = _write_table(ws, row, changes[idx])
        row += 1
    _title(ws, row, "집중도 (누계에서 상위 기관이 차지하는 비중, %)", size=10)
    row += 1
    _write_table(ws, row, analysis["집중도"], rate_cols=("차이(%p)",), share_cols=("올해", "작년"))
    ws.column_dimensions["A"].width = 26
    for col in "BCD":
        ws.column_dimensions[col].width = 18


def _plain(value):
    """Decimal 등은 엑셀이 받는 숫자로 (값은 그대로)."""
    if isinstance(value, (int, float)):
        return value
    as_float = float(value)
    return int(value) if as_float.is_integer() else as_float


def to_excel_bytes(
    report: pd.DataFrame,
    year: int,
    month: int,
    comparisons: list[tuple] | None = None,
    inst_tops: dict | None = None,
    institution_analysis: dict | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}-{month:02d}"

    header_font, header_fill, border = HEADER_FONT, HEADER_FILL, BORDER

    ws.append(REPORT_COLUMNS)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    for _, row in report.iterrows():
        values = [None if pd.isna(row[c]) else row[c] for c in REPORT_COLUMNS]
        ws.append(values)
        bold = row[ROW_TYPE] != ROW_INSTITUTION
        for col_idx, cell in enumerate(ws[ws.max_row], start=1):
            cell.border = border
            if bold:
                cell.font = Font(bold=True)
            if col_idx > 2 and cell.value is not None:
                cell.number_format = _number_format(cell.value)

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 10
    for col_idx in range(3, len(REPORT_COLUMNS) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 16
    ws.freeze_panes = "B2"  # 열 제목과 기관명 고정
    if comparisons:
        _write_compare_sheet(wb, comparisons, inst_tops)
    if institution_analysis:
        _write_institution_sheet(wb, institution_analysis)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
