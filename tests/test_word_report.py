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
