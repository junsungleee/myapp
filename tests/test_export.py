"""F7 엑셀 생성 테스트."""

from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from core.export import export_filename, to_excel_bytes
from core.report import build_report

DATA = pd.DataFrame(
    [
        (2, "2026-01-10", "국민연금", 1_000_000),
        (3, "2026-02-10", "Alpha Capital", 2500.25),
    ],
    columns=["줄번호", "일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")


def test_파일명():
    assert export_filename(2026, 3) == "해외채권_월간실적_2026-03.xlsx"


def test_엑셀_내용과_서식():
    report = build_report(DATA, {}, 2026, 2)
    ws = load_workbook(BytesIO(to_excel_bytes(report, 2026, 2))).active

    header = [c.value for c in ws[1]]
    assert header[:4] == ["기관명", "기관성격", "1월", "2월"] and header[-1] == "합계"

    rows = {ws.cell(r, 1).value: r for r in range(2, ws.max_row + 1)}
    inst = rows["국민연금"]
    assert ws.cell(inst, 3).value == 1_000_000
    assert ws.cell(inst, 3).number_format == "#,##0"
    assert ws.cell(inst, 5).value is None  # 3월(기준월 이후) 빈칸
    assert not ws.cell(inst, 1).font.bold

    total = rows["전체 합계"]
    assert ws.cell(total, 1).font.bold
    assert ws.cell(total, ws.max_column).value == 1_002_500.25  # 반올림 없음
    assert ws.cell(total, ws.max_column).number_format != "#,##0"
    assert ws.cell(rows["기관 소계"], 3).font.bold
