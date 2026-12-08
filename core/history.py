"""F10 실적 누적 저장: 저장된 실적과 이번 파일 합치기.

- 이번 파일에 있는 달은 이번 파일 내용만 쓴다 (저장된 그 달 내용은 무시).
- 나머지 달은 저장된 실적을 쓴다. 금액은 원본 숫자 그대로.
"""

from __future__ import annotations

import pandas as pd


def file_months(data: pd.DataFrame) -> list[str]:
    return sorted(data["일자"].dt.strftime("%Y-%m").unique())


def overlapping_months(data: pd.DataFrame, saved: dict[str, int]) -> list[str]:
    """이번 파일의 달 중 이미 저장된 달 (검토 완료하면 이번 파일 내용으로 바뀜)."""
    return [m for m in file_months(data) if m in saved]


def merge_with_stored(data: pd.DataFrame, stored: pd.DataFrame) -> pd.DataFrame:
    """저장된 실적 + 이번 파일 (이번 파일에 있는 달은 이번 파일 우선). 일자 순."""
    months = set(file_months(data))
    keep = stored[~stored["일자"].dt.strftime("%Y-%m").isin(months)]
    if keep.empty:
        return data.reset_index(drop=True)
    keep = keep.assign(줄번호=0)[list(data.columns)]  # 저장된 줄은 원본 줄번호가 없음
    merged = pd.concat([keep, data], ignore_index=True)
    return merged.sort_values("일자", kind="stable").reset_index(drop=True)


def stored_summary(saved: dict[str, int]) -> str | None:
    """예) "2018-01 ~ 2026-11 (107개월, 8,114줄)". 저장된 것이 없으면 None."""
    if not saved:
        return None
    months = sorted(saved)
    return f"{months[0]} ~ {months[-1]} ({len(months)}개월, {sum(saved.values()):,}줄)"
