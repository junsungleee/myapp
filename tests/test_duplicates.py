"""F2 중복 묶기 테스트."""

import pandas as pd

from core.duplicates import apply_exclusions, default_excluded, find_duplicate_groups


def _data(rows):
    return pd.DataFrame(rows, columns=["줄번호", "일자", "기관명", "채권명", "수익"]).assign(
        일자=lambda d: pd.to_datetime(d["일자"])
    )


DATA = _data(
    [
        (2, "2026-03-12", "국민연금", "KTB 2030", 100),
        (3, "2026-03-12", "국민연금", "KTB 2031", 100),  # 2행과 일자·기관·수익 같음 (채권명 달라도 묶음)
        (4, "2026-03-12", "국민연금", "KTB 2030", 200),  # 수익 다름
        (5, "2026-03-13", "국민연금", "KTB 2030", 100),  # 일자 다름
        (6, "2026-01-05", "Alpha", "UST", 50),
        (7, "2026-01-05", "Alpha", "UST", 50),
        (8, "2026-01-05", "Alpha", "UST", 50),
    ]
)


def test_묶음_찾기():
    groups = find_duplicate_groups(DATA)
    assert [list(g["줄번호"]) for g in groups] == [[6, 7, 8], [2, 3]]  # 일자순


def test_기본값은_첫_줄만_유지():
    assert default_excluded(find_duplicate_groups(DATA)) == {7, 8, 3}


def test_제외_반영_원본_유지():
    result = apply_exclusions(DATA, {3, 7})
    assert list(result["줄번호"]) == [2, 4, 5, 6, 8]
    assert len(DATA) == 7


def test_중복_없음():
    assert find_duplicate_groups(DATA.iloc[[0, 2, 3]]) == []
