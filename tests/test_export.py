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


def test_실적_비교_시트():
    from core.compare import KIND_MONTH, KIND_YEAR, comment_lines, compare

    known = {"국민연금": "기관"}
    report = build_report(DATA, known, 2026, 2)
    comparisons = [
        (KIND_MONTH, compare(DATA, known, 2026, 2, KIND_MONTH), comment_lines(DATA, known, 2026, 2, KIND_MONTH)),
        (KIND_YEAR, None, None),
    ]
    wb = load_workbook(BytesIO(to_excel_bytes(report, 2026, 2, comparisons)))
    assert wb.sheetnames == ["2026-02", "실적 비교"]
    ws = wb["실적 비교"]
    col_a = [ws.cell(r, 1).value for r in range(1, ws.max_row + 1)]

    assert col_a[0] == "전월 대비"
    assert col_a[1] == "비교 기간: 2026년 1월 vs 2026년 2월"
    assert col_a[2].startswith("2026년 1월 대비 2026년 2월 전체 실적은 997,499.75(-99.7%) 감소했습니다")
    assert col_a[3] == "구분"
    total = col_a.index("전체") + 1
    assert [ws.cell(total, c).value for c in range(2, 5)] == [1_000_000, 2500.25, -997_499.75]  # 반올림 없음
    assert ws.cell(total, 5).value == -99.749975
    retail = col_a.index("리테일") + 1
    assert ws.cell(retail, 5).value == "-"  # 비교 대상 0 → 증감률 계산 불가
    assert col_a[col_a.index("전년도 대비") + 1] == "비교할 이전 기간 데이터가 없습니다"


def test_비교_없으면_시트_하나():
    report = build_report(DATA, {}, 2026, 2)
    assert load_workbook(BytesIO(to_excel_bytes(report, 2026, 2))).sheetnames == ["2026-02"]


def test_기관_분석_시트와_기관별_증감():
    from core.compare import KIND_MONTH, comment_lines, compare, top_institution_changes
    from core.institution import concentration, new_and_lost

    known = {"국민연금": "기관"}
    report = build_report(DATA, known, 2026, 2)
    comparisons = [(KIND_MONTH, compare(DATA, known, 2026, 2, KIND_MONTH), comment_lines(DATA, known, 2026, 2, KIND_MONTH))]
    tops = {KIND_MONTH: top_institution_changes(DATA, known, 2026, 2, KIND_MONTH)}
    analysis = {"기간": "2026년 1~2월 vs 2025년 1~2월", "신규·이탈": new_and_lost(DATA, known, 2026, 2), "집중도": concentration(DATA, 2026, 2)}
    wb = load_workbook(BytesIO(to_excel_bytes(report, 2026, 2, comparisons, tops, analysis)))
    assert wb.sheetnames == ["2026-02", "실적 비교", "기관 분석"]

    ws = wb["실적 비교"]
    col_a = [ws.cell(r, 1).value for r in range(1, ws.max_row + 1)]
    up = col_a.index("기관별 증가 상위 5") + 3  # 제목(+1) 다음 줄이 열 제목, 그다음이 첫 기관
    assert [ws.cell(up, c).value for c in range(1, 7)] == ["Alpha Capital", "해외기관", 0, 2500.25, 2500.25, "-"]
    down = col_a.index("기관별 감소 상위 5") + 3
    assert [ws.cell(down, c).value for c in range(1, 6)] == ["국민연금", "기관", 1_000_000, 0, -1_000_000]

    ws = wb["기관 분석"]
    col_a = [ws.cell(r, 1).value for r in range(1, ws.max_row + 1)]
    assert col_a[0] == "기관 분석 (2026년 1~2월 vs 2025년 1~2월)"
    assert col_a.count("비교할 이전 기간 데이터가 없습니다") == 2  # 2025년 데이터 없음 → 신규·이탈 모두 안내
    top1 = col_a.index("상위 1개 기관") + 1
    assert ws.cell(top1, 2).value == 1_000_000 / 1_002_500.25 * 100
    assert ws.cell(top1, 3).value == "-"
