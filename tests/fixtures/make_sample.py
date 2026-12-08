"""가짜 일별 실적 샘플 파일을 만든다. (실제 데이터 아님)

실행: .\\.venv\\Scripts\\python.exe tests\\fixtures\\make_sample.py
결과: tests/fixtures/sample_daily.xlsx

- 2026-01-02 ~ 2026-11-27 평일, 기관 13곳
- 중복 의심 3묶음, 읽지 못한 줄 2개(일자 오류·수익 오류), 필수 열이 아닌 '비고' 열 포함
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).with_name("sample_daily.xlsx")

INSTITUTIONS = [
    "A증권 채권상품", "B은행 채권상품",
    "국민연금", "C자산운용 FICC", "D생명", "H캐피탈", "I저축은행",
    "Alpha Capital", "Beta Asset Management", "Gamma Partners",
    "E은행 신탁", "F증권 신탁", "G증권 신탁",
]
BONDS = ["KTB 3.25 2034", "UST 4.25 2034", "KEXIM 5.125 2033", "KDB 4.5 2031", "KOROIL 4.875 2029"]


def build_rows() -> list[list]:
    rng = random.Random(20261208)
    rows = []
    day = date(2026, 1, 2)
    while day <= date(2026, 11, 27):
        if day.weekday() < 5:
            for _ in range(rng.randint(1, 4)):
                inst = rng.choice(INSTITUTIONS)
                amount = rng.randrange(500_000, 30_000_000, 1000)
                rows.append([day, inst, rng.choice(BONDS), amount, ""])
        day += timedelta(days=1)

    # 소수 금액 1건 (반올림 없이 합산되는지 확인)
    rows.append([date(2026, 8, 14), "Alpha Capital", "UST 4.25 2034", 1234567.89, "소수"])

    # 중복 의심 3묶음 (일자·기관명·수익 같음)
    rows.append([date(2026, 3, 12), "국민연금", "KTB 3.25 2034", 12_500_000, "중복A"])
    rows.append([date(2026, 3, 12), "국민연금", "KTB 3.25 2034", 12_500_000, "중복A"])
    rows.append([date(2026, 7, 3), "Alpha Capital", "UST 4.25 2034", 8_340_000, "중복B"])
    rows.append([date(2026, 7, 3), "Alpha Capital", "UST 4.25 2034", 8_340_000, "중복B"])
    rows.append([date(2026, 7, 3), "Alpha Capital", "UST 4.25% 2034", 8_340_000, "중복B"])
    rows.append([date(2026, 10, 21), "E은행 신탁", "KEXIM 5.125 2033", 3_100_000, "중복C"])
    rows.append([date(2026, 10, 21), "E은행 신탁", "KDB 4.5 2031", 3_100_000, "중복C"])

    # 읽지 못한 줄 2개
    rows.append(["2026-13-45", "D생명", "KTB 3.25 2034", 1_000_000, "일자 오류"])
    rows.append([date(2026, 9, 1), "D생명", "KTB 3.25 2034", "미정", "수익 오류"])

    rows.sort(key=lambda r: str(r[0]))
    return rows


def main() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "일별실적"
    ws.append(["일자", "기관명", "채권명", "수익", "비고"])
    for row in build_rows():
        ws.append(row)
        if isinstance(row[0], date):
            ws.cell(ws.max_row, 1).number_format = "yyyy-mm-dd"
    wb.save(OUT)
    print(f"저장: {OUT} ({ws.max_row - 1}줄)")


if __name__ == "__main__":
    main()
