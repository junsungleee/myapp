"""F11 신규·이탈 기관, 집중도 테스트. 기대값은 손으로 계산한 값이다."""

import pandas as pd
import pytest

from core.institution import concentration, new_and_lost

KNOWN = {"국민연금": "기관"}

DATA = pd.DataFrame(
    [
        # 작년 1~5월: 국민연금 100, Alpha 300, Old Fund 50 (합 450)
        ("2025-01-10", "국민연금", 100),
        ("2025-03-10", "Alpha Capital", 300),
        ("2025-04-10", "Old Fund", 50),
        ("2025-07-10", "Late Fund", 70),  # 기준월(5월) 이후 → 작년 기간 밖
        # 올해 1~5월: 국민연금 200, Alpha 100, New Capital 600, Late Fund 100 (합 1,000)
        ("2026-01-10", "국민연금", 200),
        ("2026-02-10", "Alpha Capital", 100),
        ("2026-05-10", "New Capital", 600),
        ("2026-05-20", "Late Fund", 100),
    ],
    columns=["일자", "기관명", "수익"],
).assign(일자=lambda d: pd.to_datetime(d["일자"]), 채권명="B")


def test_신규_이탈_기관():
    new, lost = new_and_lost(DATA, KNOWN, 2026, 5)
    assert [list(r) for r in new.itertuples(index=False)] == [
        ["New Capital", "해외기관", 600],
        ["Late Fund", "해외기관", 100],  # 작년엔 7월에만 있어 같은 기간 기준으로는 신규
    ]
    assert [list(r) for r in lost.itertuples(index=False)] == [["Old Fund", "해외기관", 50]]
    assert new_and_lost(DATA, KNOWN, 2025, 5) is None  # 2024년 데이터 없음


def test_집중도_손계산():
    t = concentration(DATA, 2026, 5).set_index("구분")
    # 올해: 600/1000=60, (600+200+100)/1000=90, 5개=100 / 작년: 300/450=66.67, 3개=100
    assert t.loc["상위 1개 기관", "올해"] == pytest.approx(60.0)
    assert t.loc["상위 1개 기관", "작년"] == pytest.approx(66.6667, rel=1e-4)
    assert t.loc["상위 1개 기관", "차이(%p)"] == pytest.approx(-6.6667, rel=1e-4)
    assert t.loc["상위 3개 기관", "올해"] == pytest.approx(90.0)
    assert t.loc["상위 5개 기관", "작년"] == pytest.approx(100.0)


def test_집중도_작년_없으면_빈칸():
    t = concentration(DATA, 2025, 5).set_index("구분")
    assert t.loc["상위 1개 기관", "올해"] == pytest.approx(300 / 450 * 100)
    assert t.loc["상위 1개 기관", "작년"] is None and t.loc["상위 1개 기관", "차이(%p)"] is None
