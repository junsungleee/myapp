"""F1 일별 파일 읽기·검증.

- 첫 번째 시트, 첫 줄이 열 제목.
- 필수 열: 일자, 기관명, 수익, 채권명. 그 외 열은 무시.
- 기관명은 앞뒤 공백 제거, 수익은 숫자로 변환(반올림 없음).
- 일자·수익을 변환할 수 없거나 기관명이 비어 있는 줄은 "읽지 못한 줄"로 따로 돌려준다.
- 원본 파일은 읽기만 한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

REQUIRED_COLUMNS = ["일자", "기관명", "수익", "채권명"]


class LoadError(Exception):
    """화면에 그대로 보여 줄 수 있는 읽기 오류."""


@dataclass
class LoadResult:
    # 열: 줄번호(엑셀 기준), 일자(Timestamp), 기관명, 채권명, 수익
    data: pd.DataFrame
    bad_rows: list[int] = field(default_factory=list)  # 엑셀 줄 번호
    total_rows: int = 0  # 빈 줄을 뺀 전체 데이터 줄 수 (읽지 못한 줄 포함)

    @property
    def period(self) -> tuple[pd.Timestamp, pd.Timestamp] | None:
        if self.data.empty:
            return None
        return self.data["일자"].min(), self.data["일자"].max()

    @property
    def institution_count(self) -> int:
        return int(self.data["기관명"].nunique())


def is_xlsx(filename: str) -> bool:
    return str(filename).lower().endswith(".xlsx")


def _to_date(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return pd.NaT
    if isinstance(value, (pd.Timestamp, datetime, date)):
        return pd.Timestamp(value).normalize()
    if isinstance(value, (int, float)):  # 숫자는 날짜로 보지 않는다
        return pd.NaT
    try:
        text = str(value).strip().replace(".", "-").replace("/", "-")
        if not text:
            return pd.NaT
        return pd.Timestamp(text).normalize()
    except (ValueError, TypeError):
        return pd.NaT


def _to_number(value):
    """수익을 숫자로. 정수는 정수 그대로, 소수는 소수 그대로 둔다."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if pd.isna(value) else value
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError:
        return None
    return None if pd.isna(number) else number


def parse_frame(raw: pd.DataFrame) -> LoadResult:
    """엑셀에서 읽은 표(첫 줄=열 제목)를 검증·변환한다."""
    raw = raw.rename(columns=lambda c: str(c).strip())
    raw = raw.loc[:, ~raw.columns.duplicated()]  # 공백만 다른 같은 제목이 있으면 첫 열만 쓴다
    for col in REQUIRED_COLUMNS:
        if col not in raw.columns:
            raise LoadError(f"'{col}' 열을 찾을 수 없습니다. 첫 줄의 열 제목을 확인해주세요")

    raw = raw[REQUIRED_COLUMNS].copy()
    raw.insert(0, "줄번호", raw.index + 2)  # 엑셀 1행은 열 제목

    # 필수 열이 모두 빈 줄은 데이터가 아니므로 건너뛴다.
    def _blank(v) -> bool:
        return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())

    blank_mask = raw[REQUIRED_COLUMNS].apply(lambda r: all(_blank(v) for v in r), axis=1)
    raw = raw[~blank_mask]

    if raw.empty:
        raise LoadError("읽을 수 있는 데이터가 없습니다")

    dates = raw["일자"].map(_to_date)
    amounts = raw["수익"].map(_to_number)
    names = raw["기관명"].map(lambda v: "" if _blank(v) else str(v).strip())
    bonds = raw["채권명"].map(lambda v: "" if _blank(v) else str(v).strip())

    bad_mask = dates.isna() | amounts.isna() | (names == "")
    bad_rows = [int(n) for n in raw.loc[bad_mask, "줄번호"]]

    good = pd.DataFrame(
        {
            "줄번호": raw["줄번호"].astype(int),
            "일자": pd.to_datetime(dates),
            "기관명": names,
            "채권명": bonds,
            "수익": amounts,
        }
    )[~bad_mask].reset_index(drop=True)

    if good.empty:
        raise LoadError("읽을 수 있는 데이터가 없습니다")

    # 수익 열: 모두 정수면 정수형, 아니면 그대로(object → float)
    if all(isinstance(v, int) for v in good["수익"]):
        good["수익"] = good["수익"].astype("int64")
    else:
        good["수익"] = good["수익"].astype("float64")

    return LoadResult(data=good, bad_rows=bad_rows, total_rows=int(len(raw)))


def load_daily_file(file, filename: str | None = None) -> LoadResult:
    """업로드한 .xlsx 파일(경로 또는 파일 객체)을 읽는다. 원본은 수정하지 않는다."""
    name = filename or getattr(file, "name", str(file))
    if not is_xlsx(name):
        raise LoadError("엑셀(.xlsx) 파일만 올릴 수 있습니다")
    try:
        raw = pd.read_excel(file, sheet_name=0, engine="openpyxl", dtype=object)
    except Exception as exc:  # 손상된 파일 등
        raise LoadError("엑셀 파일을 열 수 없습니다. 파일을 확인해주세요") from exc
    return parse_frame(raw)
