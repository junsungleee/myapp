"""F2 중복 의심 줄 묶기.

기준: 일자 + 기관명 + 수익이 모두 같은 줄들을 한 묶음으로 본다.
자동으로 지우지 않는다. 기본값은 묶음의 첫 줄만 유지하고 나머지는 "제외" 체크.
"""

from __future__ import annotations

import pandas as pd

KEY_COLUMNS = ["일자", "기관명", "수익"]


def find_duplicate_groups(data: pd.DataFrame) -> list[pd.DataFrame]:
    """중복 의심 묶음 목록. 각 묶음은 원래 줄 순서대로 정렬된 표(줄번호 포함)."""
    if data.empty:
        return []
    dup_mask = data.duplicated(subset=KEY_COLUMNS, keep=False)
    dups = data[dup_mask]
    groups = []
    for _, group in dups.groupby(KEY_COLUMNS, sort=True):
        groups.append(group.sort_values("줄번호").reset_index(drop=True))
    groups.sort(key=lambda g: (g["일자"].iloc[0], g["줄번호"].iloc[0]))
    return groups


def default_excluded(groups: list[pd.DataFrame]) -> set[int]:
    """기본 제외 줄번호: 각 묶음에서 첫 줄을 뺀 나머지."""
    excluded: set[int] = set()
    for group in groups:
        excluded.update(int(n) for n in group["줄번호"].iloc[1:])
    return excluded


def apply_exclusions(data: pd.DataFrame, excluded_rows: set[int]) -> pd.DataFrame:
    """사용자가 확인한 제외 줄을 뺀 데이터. 원본 표는 바꾸지 않는다."""
    return data[~data["줄번호"].isin(excluded_rows)].reset_index(drop=True)
