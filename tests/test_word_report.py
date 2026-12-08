"""F9 워드 보고서 테스트. 기대값은 손으로 계산한 값이다."""

import base64
from datetime import date
from io import BytesIO

import pandas as pd
import pytest
from docx import Document

from core.compare import KIND_MONTH, KIND_QUARTER, KIND_YEAR, comment_lines, compare
from core.report import build_report
from core.word_report import build_word_report, key_comparison, month_summary, report_filename, top_institutions

KNOWN = {"국민연금": "기관"}
DATA = pd.DataFrame(
    [
        (2, "2026-01-10", "국민연금", 100),
        (3, "2026-01-20", "A증권 채권상품", 20),
        (4, "2026-02-05", "국민연금", 50),
        (5, "2026-03-05", "Alpha Capital", 30),
        (6, "2026-04-01", "국민연금", 200),
        (7, "2026-05-02", "A증권 채권상품", 70),
        (8, "2026-05-31", "국민연금", 10),
    ],
    columns=["줄번호", "일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _items():
    return [
        (kind, compare(DATA, KNOWN, 2026, 5, kind), comment_lines(DATA, KNOWN, 2026, 5, kind))
        for kind in (KIND_MONTH, KIND_QUARTER, KIND_YEAR)
    ]


def test_파일명():
    assert report_filename(2026, 3) == "해외채권_월간보고서_2026-03.docx"


def test_기준월_요약_손계산():
    s = month_summary(DATA, KNOWN, 2026, 5).set_index("구분")
    # 5월: 리테일 70 + 기관 10 = 80 / 1~5월: 기관 360, 리테일 90, 해외기관 30, 합 480
    assert s.loc["전체", "기준월"] == 80 and s.loc["전체", "누계"] == 480
    assert s.loc["기관", "누계"] == 360
    assert s.loc["기관", "비중"] == pytest.approx(75.0)
    assert s.loc["해외기관", "비중"] == pytest.approx(6.25)
    assert s.loc["커스터디", "누계"] == 0 and s.loc["커스터디", "비중"] == 0


def test_상위_기관():
    top = top_institutions(build_report(DATA, KNOWN, 2026, 5), n=2)
    assert top == [("국민연금", "기관", 360), ("A증권 채권상품", "리테일", 90)]


def test_요약_표는_전년도_없으면_첫_비교():
    items = _items()  # 2025년 데이터 없음 → 전년도 대비 불가
    assert key_comparison(items)[0] == KIND_MONTH
    assert key_comparison([(KIND_YEAR, None, None)]) is None


def test_워드_내용():
    report = build_report(DATA, KNOWN, 2026, 5)
    content = build_word_report(
        2026, 5, month_summary(DATA, KNOWN, 2026, 5), _items(), top_institutions(report), PNG_1PX, date(2026, 12, 8)
    )
    doc = Document(BytesIO(content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "해외채권 월간실적 보고 (2026년 5월)" in text
    assert "작성일 2026년 12월 8일" in text
    assert "2026년 5월 실적은 80, 2026년 1~5월 누계는 480입니다." in text
    assert "■ 전월 대비: 2026년 4월 대비 2026년 5월 전체 실적은 120(-60.0%) 감소했습니다" in text
    assert "■ 전년도 대비: 비교할 이전 기간 데이터가 없습니다." in text
    assert len(doc.inline_shapes) == 1  # 추이 그래프 그림

    summary, key, top = doc.tables
    assert [c.text for c in summary.rows[2].cells] == ["기관", "10", "360", "75.0"]
    assert [c.text for c in key.rows[2].cells] == ["기관", "200", "10", "-190", "-95.0"]
    assert [c.text for c in top.rows[1].cells] == ["1", "국민연금", "기관", "360"]
    assert len(top.rows) == 4  # 제목 + 기관 3곳


def test_그래프_없으면_그림_빼고_번호_당김():
    content = build_word_report(2026, 5, month_summary(DATA, KNOWN, 2026, 5), _items(), [], None, date(2026, 12, 8))
    doc = Document(BytesIO(content))
    assert len(doc.inline_shapes) == 0
    assert any(p.text == "3. 1~5월 누계 상위 0개 기관" for p in doc.paragraphs)


def test_성격별_월별_실적_손계산():
    from core.word_report import monthly_by_type

    rows = monthly_by_type(DATA, KNOWN, 2026, 5)
    assert [label for label, _ in rows] == ["1월", "2월", "3월", "4월", "5월", "1~5월 누계"]
    jan = rows[0][1]
    assert (jan["리테일"], jan["기관"], jan["전체"]) == (20, 100, 120)
    assert rows[-1][1]["기관"] == 360 and rows[-1][1]["전체"] == 480


DATA_2Y = pd.concat(
    [
        DATA,
        pd.DataFrame(
            [(9, "2025-02-01", "국민연금", 60), (10, "2025-05-15", "Alpha Capital", 40), (11, "2025-06-01", "국민연금", 999)],
            columns=["줄번호", "일자", "기관명", "수익"],
        ).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B"),
    ],
    ignore_index=True,
)


def test_분기별_전년_대비_손계산():
    from core.word_report import quarterly_vs_last_year

    assert quarterly_vs_last_year(DATA, KNOWN, 2026, 5) is None  # 2025년 데이터 없음
    rows = quarterly_vs_last_year(DATA_2Y, KNOWN, 2026, 5)
    assert [label for label, _, _ in rows] == ["1분기", "2분기(4~5월)"]
    q1_prev, q1_cur = rows[0][1], rows[0][2]
    assert (q1_prev["전체"], q1_cur["전체"], q1_cur["해외기관"]) == (60, 200, 30)
    q2_prev, q2_cur = rows[1][1], rows[1][2]
    assert (q2_prev["해외기관"], q2_prev["전체"], q2_cur["전체"]) == (40, 40, 280)  # 2025년 6월(999)은 빠짐


def test_워드_2페이지_참고_자료():
    from core.word_report import Appendix, monthly_by_type, quarterly_vs_last_year

    appendix = Appendix(
        bar_png=PNG_1PX,
        bar_caption="[전월 대비] 2026년 4월 vs 2026년 5월",
        donut_png=PNG_1PX,
        monthly=monthly_by_type(DATA_2Y, KNOWN, 2026, 5),
        quarterly=quarterly_vs_last_year(DATA_2Y, KNOWN, 2026, 5),
    )
    content = build_word_report(
        2026, 5, month_summary(DATA_2Y, KNOWN, 2026, 5), _items(), [], PNG_1PX, date(2026, 12, 8), appendix
    )
    doc = Document(BytesIO(content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "참고 자료 (2026년 5월)" in text
    assert "5. 성격별 비교·비중" in text and "6. 성격별 월별 실적" in text and "7. 분기별 전년 대비 실적" in text
    assert len(doc.inline_shapes) == 3  # 추이 + 막대 + 도넛

    monthly, quarterly = doc.tables[-2], doc.tables[-1]
    assert [c.text for c in monthly.rows[-1].cells] == ["1~5월 누계", "90", "360", "30", "0", "480"]
    assert [c.text for c in quarterly.rows[1].cells] == ["1분기", "2025년", "0", "60", "0", "0", "60"]
    assert [c.text for c in quarterly.rows[3].cells] == ["", "증감률(%)", "-", "+150.0", "-", "-", "+233.3"]


def test_전년_없으면_분기표_대신_안내():
    from core.word_report import Appendix, monthly_by_type

    appendix = Appendix(None, "", None, monthly_by_type(DATA, KNOWN, 2026, 5), None)
    content = build_word_report(2026, 5, month_summary(DATA, KNOWN, 2026, 5), _items(), [], None, date(2026, 12, 8), appendix)
    text = "\n".join(p.text for p in Document(BytesIO(content)).paragraphs)
    assert "4. 성격별 월별 실적" in text  # 그림이 없으면 차트 절을 빼고 번호를 당김
    assert "2025년 1~5월 데이터가 없어 분기별 전년 대비 표를 넣지 않았습니다." in text


def test_워드_3페이지_기관_분석():
    from core.compare import top_institution_changes
    from core.institution import concentration, new_and_lost
    from core.word_report import InstitutionPage

    page = InstitutionPage(
        "[전년도 대비] 2025년 1~5월 vs 2026년 1~5월",
        top_institution_changes(DATA_2Y, KNOWN, 2026, 5, KIND_YEAR),
        {"기간": "2026년 1~5월 vs 2025년 1~5월", "신규·이탈": new_and_lost(DATA_2Y, KNOWN, 2026, 5), "집중도": concentration(DATA_2Y, 2026, 5)},
    )
    content = build_word_report(2026, 5, month_summary(DATA_2Y, KNOWN, 2026, 5), _items(), [], None, date(2026, 12, 8), None, page)
    doc = Document(BytesIO(content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "기관 분석 (2026년 5월)" in text
    assert "4. 기관별 증감 상위" in text and "6. 기관 집중도 (누계에서 상위 기관이 차지하는 비중, %)" in text
    # 2025년 1~5월: 국민연금 60, Alpha 40 / 2026년 1~5월: 국민연금 360, 리테일 90, Alpha 30
    assert "신규 1곳, 이탈 0곳입니다. (신규는 올해, 이탈은 작년 같은 기간 실적)" in text
    up, down, new, share = doc.tables[-4:]
    assert [c.text for c in up.rows[1].cells] == ["국민연금", "기관", "60", "360", "300", "+500.0"]
    assert [c.text for c in down.rows[1].cells] == ["Alpha Capital", "해외기관", "40", "30", "-10", "-25.0"]
    assert [c.text for c in new.rows[1].cells] == ["A증권 채권상품", "리테일", "90"]
    assert [c.text for c in share.rows[1].cells] == ["상위 1개 기관", "75.0", "60.0", "+15.0"]
