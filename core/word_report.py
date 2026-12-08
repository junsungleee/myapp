"""F9 워드 보고서 생성 (규칙 기반, AI 없음).

- 1페이지: 기준월 실적 요약, 실적 비교 코멘트(F8)와 요약 표 1개, 연도별 추이 그림, 누계 상위 5개 기관
- 2페이지(참고 자료): 비교 막대·누계 비중 도넛 그림, 성격별 월별 실적 표, 분기별 전년 대비 표
- 3페이지(기관 분석, F11): 기관별 증감 상위, 신규·이탈 기관, 집중도
- 파일명: 해외채권_월간보고서_YYYY-MM.docx
- 금액은 원본 숫자 그대로(천 단위 쉼표). 비율은 표시만 소수 첫째 자리.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from io import BytesIO

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import _Cell

from core.compare import (
    GROUPS,
    INST_COLUMNS,
    KIND_YEAR,
    NO_DATA_TEXT,
    SUMMARY_COLUMNS,
    TOTAL,
    Period,
    _quarter_label,
    change_rate,
    group_totals,
    has_data,
)
from core.report import ROW_INSTITUTION, ROW_TYPE

FONT = "맑은 고딕"
NAVY = RGBColor(0x1F, 0x38, 0x64)
NAVY_HEX = "1F3864"
TOTAL_FILL = "F2F2F2"
TOP_N = 5
NEW_LOST_LIMIT = 10  # 신규·이탈 기관은 금액 큰 순으로 이만큼만 싣고 "외 N곳"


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


def ytd_label(month: int) -> str:
    return f"1~{month}월" if month > 1 else "1월"


def monthly_by_type(data: pd.DataFrame, known: dict[str, str], year: int, month: int) -> list[tuple[str, dict]]:
    """성격별 월별 실적: 1월~기준월 한 줄씩 + 마지막 누계 줄. 값은 {구분: 금액}."""
    rows = [(f"{m}월", group_totals(data, known, Period((year, m), (year, m), ""))) for m in range(1, month + 1)]
    rows.append((f"{ytd_label(month)} 누계", group_totals(data, known, Period((year, 1), (year, month), ""))))
    return rows


def quarterly_vs_last_year(
    data: pd.DataFrame, known: dict[str, str], year: int, month: int
) -> list[tuple[str, dict, dict]] | None:
    """분기별 (분기 이름, 전년 {구분: 금액}, 올해 {구분: 금액}). 기준월이 분기 중간이면 두 해 모두 같은 달까지만.
    전년 1월~기준월에 데이터가 없으면 None."""
    if not has_data(data, Period((year - 1, 1), (year - 1, month), "")):
        return None
    rows = []
    for q in range(1, (month - 1) // 3 + 2):
        start, end = 3 * q - 2, min(3 * q, month)
        prev = group_totals(data, known, Period((year - 1, start), (year - 1, end), ""))
        cur = group_totals(data, known, Period((year, start), (year, end), ""))
        rows.append((_quarter_label(q, month), prev, cur))
    return rows


@dataclass
class Appendix:
    """2페이지 참고 자료. 그림은 화면(app.py)에서 만든 PNG, 변환에 실패하면 None."""

    bar_png: bytes | None
    bar_caption: str
    donut_png: bytes | None
    monthly: list[tuple[str, dict]]
    quarterly: list[tuple[str, dict, dict]] | None


@dataclass
class InstitutionPage:
    """3페이지 기관 분석 (F11). tops: (증가 상위, 감소 상위) 또는 None, analysis: 앱의 institution_analysis()."""

    tops_caption: str
    tops: tuple[pd.DataFrame, pd.DataFrame] | None
    analysis: dict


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


def _picture(cell_or_doc, png: bytes, width_cm: float, caption: str) -> None:
    para = cell_or_doc.paragraphs[0] if isinstance(cell_or_doc, _Cell) else cell_or_doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.paragraph_format.line_spacing = 1.0  # 그림은 고정 줄 간격이면 잘린다
    para.add_run().add_picture(BytesIO(png), width=Cm(width_cm))
    cap = cell_or_doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = cap.add_run(caption)
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)


def _write_appendix(doc, year: int, month: int, appendix: Appendix, first_no: int) -> int:
    """2페이지를 쓰고 다음 절 번호를 돌려준다."""
    _page_title(doc, f"참고 자료 ({year}년 {month}월)")
    no = first_no
    ytd = ytd_label(month)

    charts = [(appendix.bar_png, 10.6, appendix.bar_caption), (appendix.donut_png, 6.4, f"{ytd} 누계 성격별 비중")]
    charts = [c for c in charts if c[0]]
    if charts:
        _heading(doc, f"{no}. 성격별 비교·비중")
        no += 1
        holder = doc.add_table(rows=1, cols=len(charts))
        holder.alignment = WD_TABLE_ALIGNMENT.CENTER
        for cell, (png, width, caption) in zip(holder.rows[0].cells, charts):
            cell.width = Cm(width + 0.3)
            _picture(cell, png, width, caption)

    _heading(doc, f"{no}. 성격별 월별 실적")
    no += 1
    _table(
        doc,
        ["월"] + GROUPS,
        [[label] + [fmt_amount(values[g]) for g in GROUPS] for label, values in appendix.monthly],
        [2.4] + [3.0] * len(GROUPS),
        bold_last=True,
    )

    _heading(doc, f"{no}. 분기별 전년 대비 실적")
    no += 1
    if appendix.quarterly is None:
        _paragraph(doc, f"{year - 1}년 {ytd} 데이터가 없어 분기별 전년 대비 표를 넣지 않았습니다.")
        return no
    rows = []
    for label, prev, cur in appendix.quarterly:
        rows.append([label, f"{year - 1}년"] + [fmt_amount(prev[g]) for g in GROUPS])
        rows.append(["", f"{year}년"] + [fmt_amount(cur[g]) for g in GROUPS])
        rows.append(["", "증감률(%)"] + [fmt_rate(change_rate(prev[g], cur[g])) for g in GROUPS])
    table = _table(doc, ["분기", "구분"] + GROUPS, rows, [2.6, 1.8] + [2.6] * len(GROUPS), left_cols=2)
    for r_idx in range(3, len(table.rows), 3):  # 증감률 줄은 옅은 회색
        for cell in table.rows[r_idx].cells:
            _shade(cell, TOTAL_FILL)
    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(3)
    run = note.add_run("※ 증감률 \"-\"는 전년 값이 0이라 계산할 수 없는 경우.")
    run.font.size = Pt(7.5)
    run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    return no


def _page_title(doc, text: str) -> None:
    """새 페이지 제목. 쪽 나눔 줄을 따로 두면 앞 페이지가 꽉 찰 때 빈 페이지가 생겨 제목 문단에 "앞에서 쪽 나눔"을 건다."""
    title = doc.add_paragraph()
    title.paragraph_format.page_break_before = True
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.line_spacing = Pt(20)
    run = title.add_run(text)
    run.bold = True
    run.font.size = Pt(13)
    run.font.color.rgb = NAVY


def _sub(doc, text: str) -> None:
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(3)
    para.paragraph_format.space_after = Pt(2)
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(9)


INST_WIDTHS = [4.4, 2.0, 2.9, 2.9, 2.9, 2.3]


def _write_institution_page(doc, year: int, month: int, page: InstitutionPage, first_no: int) -> None:
    _page_title(doc, f"기관 분석 ({year}년 {month}월)")
    no = first_no

    _heading(doc, f"{no}. 기관별 증감 상위")
    no += 1
    if page.tops is None:
        _paragraph(doc, NO_DATA_TEXT + ".")
    else:
        _paragraph(doc, page.tops_caption)
        for frame, title in ((page.tops[0], "증가 상위 5"), (page.tops[1], "감소 상위 5")):
            _sub(doc, title)
            if frame.empty:
                _paragraph(doc, "해당 기관이 없습니다.")
                continue
            _table(
                doc,
                INST_COLUMNS,
                [
                    [r["기관명"], r["기관성격"], fmt_amount(r["비교 대상"]), fmt_amount(r["이번"]),
                     fmt_amount(r["증감액"]), fmt_rate(r["증감률(%)"])]
                    for _, r in frame.iterrows()
                ],
                INST_WIDTHS,
                left_cols=2,
            )

    analysis = page.analysis
    _heading(doc, f"{no}. 신규·이탈 기관 ({analysis['기간']})")
    no += 1
    changes = analysis["신규·이탈"]
    if changes is None:
        _paragraph(doc, NO_DATA_TEXT + ".")
    else:
        _paragraph(doc, f"신규 {len(changes[0])}곳, 이탈 {len(changes[1])}곳입니다. (신규는 올해, 이탈은 작년 같은 기간 실적)")
        for frame, title in ((changes[0], "신규 기관"), (changes[1], "이탈 기관")):
            if frame.empty:
                continue
            shown = frame.head(NEW_LOST_LIMIT)
            more = len(frame) - len(shown)
            _sub(doc, title + (f" (금액 상위 {len(shown)}곳, 외 {more}곳)" if more else ""))
            _table(
                doc,
                ["기관명", "기관성격", "실적"],
                [[r["기관명"], r["기관성격"], fmt_amount(r["금액"])] for _, r in shown.iterrows()],
                [8.0, 3.4, 6.0],
                left_cols=2,
            )

    _heading(doc, f"{no}. 기관 집중도 (누계에서 상위 기관이 차지하는 비중, %)")
    share = analysis["집중도"]
    this_label, last_label = analysis["기간"].split(" vs ")
    _table(
        doc,
        ["구분", this_label, last_label, "차이(%p)"],
        [
            [r["구분"], fmt_rate(r["올해"], sign=False), fmt_rate(r["작년"], sign=False), fmt_rate(r["차이(%p)"])]
            for _, r in share.iterrows()
        ],
        [4.4, 4.4, 4.4, 4.2],
    )


def build_word_report(
    year: int,
    month: int,
    summary: pd.DataFrame,
    comparisons: list[tuple],
    top: list[tuple[str, str, object]],
    chart_png: bytes | None,
    created: date,
    appendix: Appendix | None = None,
    institutions: InstitutionPage | None = None,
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
    ytd = ytd_label(month)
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
    top_no = 4 if chart_png else 3
    _heading(doc, f"{top_no}. {ytd} 누계 상위 {len(top)}개 기관")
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

    no = top_no + 1
    if appendix is not None:
        no = _write_appendix(doc, year, month, appendix, no)
    if institutions is not None:
        _write_institution_page(doc, year, month, institutions, no)

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
