"""F1 읽기·검증 테스트."""

from datetime import datetime

import pandas as pd
import pytest

from core.loader import LoadError, load_daily_file, parse_frame


def _raw(rows, columns=("일자", "기관명", "수익", "채권명", "비고")):
    return pd.DataFrame(rows, columns=list(columns), dtype=object)


def test_정상_읽기와_읽지_못한_줄():
    raw = _raw(
        [
            (datetime(2026, 1, 2), "  국민연금 ", 1000, "KTB", "x"),  # 엑셀 2행
            ("2026-01-03", "Alpha Capital", "1,234.5", "UST", None),  # 3행: 문자열 날짜·쉼표 숫자
            ("날짜아님", "국민연금", 10, "KTB", None),  # 4행: 일자 오류
            (datetime(2026, 1, 4), "국민연금", "abc", "KTB", None),  # 5행: 수익 오류
            (None, None, None, None, None),  # 6행: 빈 줄 → 건너뜀
            (datetime(2026, 1, 5), "", 10, "KTB", None),  # 7행: 기관명 없음
        ]
    )
    result = parse_frame(raw)
    assert result.bad_rows == [4, 5, 7]
    assert result.total_rows == 5
    assert list(result.data["기관명"]) == ["국민연금", "Alpha Capital"]
    assert list(result.data["수익"]) == [1000, 1234.5]
    assert list(result.data["줄번호"]) == [2, 3]
    assert result.institution_count == 2


def test_정수_수익은_정수_유지():
    raw = _raw([(datetime(2026, 1, 2), "A", 12_500_000, "B", None)])
    result = parse_frame(raw)
    assert result.data["수익"].dtype == "int64"
    assert result.data["수익"].iloc[0] == 12_500_000


def test_필수_열_없음():
    raw = pd.DataFrame({"일자": [datetime(2026, 1, 2)], "기관명": ["A"], "채권명": ["B"]})
    with pytest.raises(LoadError, match="'수익' 열을 찾을 수 없습니다"):
        parse_frame(raw)


def test_데이터_없음():
    raw = _raw([(None, None, None, None, None)])
    with pytest.raises(LoadError, match="읽을 수 있는 데이터가 없습니다"):
        parse_frame(raw)


def test_모든_줄을_읽지_못함():
    raw = _raw([("날짜아님", "A", 10, "B", None), (datetime(2026, 1, 2), "A", "abc", "B", None)])
    with pytest.raises(LoadError, match="읽을 수 있는 데이터가 없습니다"):
        parse_frame(raw)


def test_열_제목_공백과_중복():
    raw = pd.DataFrame(
        [[datetime(2026, 1, 2), "A", 10, "B", "X"]],
        columns=[" 일자", "기관명 ", "수익", "채권명", "일자"],
        dtype=object,
    )
    result = parse_frame(raw)
    assert result.data["일자"].iloc[0] == pd.Timestamp("2026-01-02")


def test_손상된_엑셀(tmp_path):
    path = tmp_path / "broken.xlsx"
    path.write_bytes(b"not an excel file")
    with pytest.raises(LoadError, match="엑셀 파일을 열 수 없습니다"):
        load_daily_file(str(path))


def test_xlsx_아닌_파일():
    with pytest.raises(LoadError, match=r"엑셀\(.xlsx\) 파일만"):
        load_daily_file("data.csv")


def test_엑셀_파일_읽기_원본_유지(tmp_path):
    path = tmp_path / "daily.xlsx"
    _raw([(datetime(2026, 2, 3), "국민연금", 500, "KTB", "메모")]).to_excel(path, index=False)
    before = path.read_bytes()
    result = load_daily_file(str(path))
    assert result.data["일자"].iloc[0] == pd.Timestamp("2026-02-03")
    assert path.read_bytes() == before  # 원본 수정 없음
