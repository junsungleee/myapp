"""F7 엑셀 생성.

- 미리보기와 같은 표를 .xlsx로 만든다.
- 파일명: 해외채권_월간실적_YYYY-MM.xlsx
- 소계·합계 줄은 굵게, 숫자는 천 단위 쉼표. 값은 원본 숫자 그대로(반올림 없음).
- 두 번째 시트 "실적 비교": 비교 종류마다 비교 기간, 자동 분석 코멘트, 요약 표.
"""

from __future__ import annotations

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.compare import NO_DATA_TEXT, SUMMARY_COLUMNS, TOTAL
from core.report import REPORT_COLUMNS, ROW_INSTITUTION, ROW_TYPE

COMPARE_SHEET = "실적 비교"
RATE_FORMAT = '+#,##0.0;-#,##0.0;0.0'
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


def _write_compare_sheet(wb: Workbook, comparisons: list[tuple]) -> None:
    """comparisons: (비교 종류, Comparison 또는 None, 코멘트 줄 목록 또는 None) 목록."""
    ws = wb.create_sheet(COMPARE_SHEET)
    width = len(SUMMARY_COLUMNS)
    row = 1
    for kind, result, lines in comparisons:
        ws.cell(row=row, column=1, value=kind).font = Font(bold=True, size=12, color="1F3864")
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
        ws.row_dimensions[row].height = 48
        row += 1
        for col_idx, name in enumerate(SUMMARY_COLUMNS, start=1):
            cell = ws.cell(row=row, column=col_idx, value=name)
            cell.font, cell.fill, cell.border = HEADER_FONT, HEADER_FILL, BORDER
            cell.alignment = Alignment(horizontal="center")
        row += 1
        for _, item in result.summary.iterrows():
            bold = item["구분"] == TOTAL
            for col_idx, name in enumerate(SUMMARY_COLUMNS, start=1):
                value = item[name]
                if value is None or (isinstance(value, float) and pd.isna(value)):
                    value = "-" if name == "증감률(%)" else None
                elif not isinstance(value, str):
                    value = float(value) if name == "증감률(%)" else _plain(value)
                cell = ws.cell(row=row, column=col_idx, value=value)
                cell.border = BORDER
                if bold:
                    cell.font = Font(bold=True)
                if col_idx > 1:
                    if isinstance(value, str):
                        cell.alignment = Alignment(horizontal="right")
                    else:
                        cell.number_format = RATE_FORMAT if name == "증감률(%)" else _number_format(value)
            row += 1
        row += 1
    ws.column_dimensions["A"].width = 16
    for col_idx in range(2, width + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 20


def _plain(value):
    """Decimal 등은 엑셀이 받는 숫자로 (값은 그대로)."""
    if isinstance(value, (int, float)):
        return value
    as_float = float(value)
    return int(value) if as_float.is_integer() else as_float


def to_excel_bytes(report: pd.DataFrame, year: int, month: int, comparisons: list[tuple] | None = None) -> bytes:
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
        _write_compare_sheet(wb, comparisons)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
