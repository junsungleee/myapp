"""F7 엑셀 생성.

- 미리보기와 같은 표를 .xlsx로 만든다.
- 파일명: 해외채권_월간실적_YYYY-MM.xlsx
- 소계·합계 줄은 굵게, 숫자는 천 단위 쉼표. 값은 원본 숫자 그대로(반올림 없음).
"""

from __future__ import annotations

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.report import REPORT_COLUMNS, ROW_INSTITUTION, ROW_TYPE

INT_FORMAT = "#,##0"
DECIMAL_FORMAT = "#,##0.##########"  # 소수가 있는 값만: 자릿수를 자르지 않도록


def export_filename(year: int, month: int) -> str:
    return f"해외채권_월간실적_{year}-{month:02d}.xlsx"


def _number_format(value) -> str:
    if isinstance(value, float) and not value.is_integer():
        return DECIMAL_FORMAT
    return INT_FORMAT


def to_excel_bytes(report: pd.DataFrame, year: int, month: int) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}-{month:02d}"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F3864")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(top=thin, bottom=thin, left=thin, right=thin)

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

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
