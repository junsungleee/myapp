"""F9 워드 보고서 생성 (규칙 기반, AI 없음).

- A4 1페이지: 기준월 실적 요약, 실적 비교 코멘트(F8)와 요약 표 1개, 연도별 추이 그림, 누계 상위 5개 기관
- 파일명: 해외채권_월간보고서_YYYY-MM.docx
- 금액은 원본 숫자 그대로(천 단위 쉼표). 비율은 표시만 소수 첫째 자리.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from core.compare import GROUPS, KIND_YEAR, SUMMARY_COLUMNS, TOTAL, Period, group_totals
from core.report import ROW_INSTITUTION, ROW_TYPE

FONT = "맑은 고딕"
NAVY = RGBColor(0x1F, 0x38, 0x64)
NAVY_HEX = "1F3864"
TOTAL_FILL = "F2F2F2"
TOP_N = 5


def report_filename(year: int, month: int) -> str:
    return f"해외채권_월간보고서_{year}-{month:02d}.docx"


def fmt_amount(value) -> str:
    """천 단위 쉼표만 (반올림·단위 변환 없음). 빈 값은 "-"."""
    if value is None:
        return "-"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value:,}"


def fmt_rate(value: float | None, sign: bool = True) -> str:
    if value is None:
        return "-"
    return f"{value:+,.1f}" if sign else f"{value:,.1f}"


def month_summary(data: pd.DataFrame, known: dict[str, str], year: int, month: int) -> pd.DataFrame:
    """성격별 기준월 실적, 1월~기준월 누계, 누계 비중(%). 행: 리테일·기관·해외기관·커스터디·전체."""
    this_month = group_totals(data, known, Period((year, month), (year, month), ""))
    to_date = group_totals(data, known, Period((year, 1), (year, month), ""))
    total = to_date[TOTAL]
    rows = []
    for group in GROUPS:
        share = None if total == 0 else float(to_date[group]) / float(total) * 100
        rows.append({"구분": group, "기준월": this_month[group], "누계": to_date[group], "비중": share})
    return pd.DataFrame(rows, dtype=object)


def top_institutions(report: pd.DataFrame, n: int = TOP_N) -> list[tuple[str, str, object]]:
    """보고표(F5) 기관 줄 중 1월~기준월 합계가 큰 n곳. 같은 금액이면 기관명 순."""
    inst = report[report[ROW_TYPE] == ROW_INSTITUTION]
    rows = [(r["기관명"], r["기관성격"], r["합계"]) for _, r in inst.iterrows()]
    rows.sort(key=lambda r: (-float(r[2] or 0), r[0]))
    return rows[:n]


def key_comparison(comparisons: list[tuple]):
    """보고서에 표로 넣을 비교 1개: 전년도 대비, 안 되면 비교 가능한 첫 항목. 없으면 None."""
    available = [c for c in comparisons if c[1] is not None]
    for item in available:
        if item[0] == KIND_YEAR:
            return item
    return available[0] if available else None


# ---------- 워드 서식 ----------

def _shade(cell, hex_color: str) -> None:
    tc_pr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _cell_text(cell, text: str, bold=False, color=None, align=WD_ALIGN_PARAGRAPH.LEFT, size=8.5) -> None:
    para = cell.paragraphs[0]
    para.alignment = align
    para.paragraph_format.space_after = Pt(0)
    para.paragraph_format.line_spacing = Pt(12.5)  # 맑은 고딕은 기본 줄 높이가 커서 고정값으로
    run = para.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def _table(doc, header: list[str], rows: list[list[str]], widths_cm: list[float], bold_last=False, left_cols=1):
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, name in enumerate(header):
        cell = table.rows[0].cells[i]
        _shade(cell, NAVY_HEX)
        _cell_text(cell, name, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF), align=WD_ALIGN_PARAGRAPH.CENTER)
    for r_idx, values in enumerate(rows):
        cells = table.add_row().cells
        last = bold_last and r_idx == len(rows) - 1
        for i, value in enumerate(values):
            align = WD_ALIGN_PARAGRAPH.LEFT if i < left_cols else WD_ALIGN_PARAGRAPH.RIGHT
            _cell_text(cells[i], value, bold=last, align=align)
            if last:
                _shade(cells[i], TOTAL_FILL)
    for row in table.rows:
        for i, width in enumerate(widths_cm):
            row.cells[i].width = Cm(width)
    return table


def _heading(doc, text: str) -> None:
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(6)
    para.paragraph_format.space_after = Pt(2)
    para.paragraph_format.line_spacing = Pt(15)
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = NAVY


def _paragraph(doc, text: str, bold_prefix: str = "") -> None:
    para = doc.add_paragraph()
    para.paragraph_format.space_after = Pt(2)
    if bold_prefix:
        para.add_run(bold_prefix).bold = True
    para.add_run(text)


def _setup(doc) -> None:
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(1.5)
    section.left_margin = section.right_margin = Cm(1.8)
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(9)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = Pt(12.5)  # 1페이지에 맞추려고 고정 줄 간격


def build_word_report(
    year: int,
    month: int,
    summary: pd.DataFrame,
    comparisons: list[tuple],
    top: list[tuple[str, str, object]],
    chart_png: bytes | None,
    created: date,
) -> bytes:
    """comparisons: (비교 종류, Comparison 또는 None, 코멘트 줄 목록 또는 None) 목록 (엑셀 "실적 비교" 시트와 같음)."""
    doc = Document()
    _setup(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.line_spacing = Pt(22)
    run = title.add_run(f"해외채권 월간실적 보고 ({year}년 {month}월)")
    run.bold = True
    run.font.size = Pt(16)
    run.font.color.rgb = NAVY
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sub.add_run(f"작성일 {created.year}년 {created.month}월 {created.day}일").font.size = Pt(8.5)

    # 1. 기준월 실적 요약
    _heading(doc, "1. 기준월 실적 요약")
    total = summary[summary["구분"] == TOTAL].iloc[0]
    ytd = f"1~{month}월" if month > 1 else "1월"
    _paragraph(
        doc,
        f"{year}년 {month}월 실적은 {fmt_amount(total['기준월'])}, {year}년 {ytd} 누계는 {fmt_amount(total['누계'])}입니다.",
    )
    _table(
        doc,
        ["구분", f"{month}월", f"{ytd} 누계", "누계 비중(%)"],
        [
            [r["구분"], fmt_amount(r["기준월"]), fmt_amount(r["누계"]), fmt_rate(r["비중"], sign=False)]
            for _, r in summary.iterrows()
        ],
        [4.0, 4.4, 4.4, 4.6],
        bold_last=True,
    )

    # 2. 실적 비교
    _heading(doc, "2. 실적 비교")
    for kind, result, lines in comparisons:
        if result is None:
            _paragraph(doc, "비교할 이전 기간 데이터가 없습니다.", bold_prefix=f"■ {kind}: ")
        else:
            _paragraph(doc, " ".join(lines or []), bold_prefix=f"■ {kind}: ")
    key = key_comparison(comparisons)
    if key is not None:
        kind, result, _ = key
        note = doc.add_paragraph()
        note.paragraph_format.space_before = Pt(3)
        note.paragraph_format.space_after = Pt(2)
        note.add_run(f"[{kind}] {result.period_text}").font.size = Pt(8.5)
        _table(
            doc,
            SUMMARY_COLUMNS,
            [
                [
                    r["구분"],
                    fmt_amount(r["비교 대상"]),
                    fmt_amount(r["이번"]),
                    fmt_amount(r["증감액"]),
                    fmt_rate(r["증감률(%)"]),
                ]
                for _, r in result.summary.iterrows()
            ],
            [2.8, 3.9, 3.9, 3.6, 3.2],
            bold_last=True,
        )

    # 3. 연도별 월 실적 추이
    if chart_png:
        _heading(doc, "3. 연도별 월 실적 추이")
        pic = doc.add_paragraph()
        pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic.paragraph_format.line_spacing = 1.0  # 그림은 고정 줄 간격이면 잘린다
        pic.add_run().add_picture(BytesIO(chart_png), width=Cm(17.0))

    # 4. 누계 상위 기관
    _heading(doc, f"{4 if chart_png else 3}. {ytd} 누계 상위 {len(top)}개 기관")
    _table(
        doc,
        ["순위", "기관명", "기관성격", f"{ytd} 누계"],
        [[str(i), name, category, fmt_amount(amount)] for i, (name, category, amount) in enumerate(top, start=1)],
        [1.6, 7.0, 3.4, 5.4],
        left_cols=3,
    )

    foot = doc.add_paragraph()
    foot.paragraph_format.space_before = Pt(6)
    run = foot.add_run("※ 업로드한 일별 실적 파일(중복 제외)로 앱이 자동 작성. 금액은 원본 숫자 그대로이며 비율은 소수 첫째 자리 표시.")
    run.font.size = Pt(7.5)
    run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
