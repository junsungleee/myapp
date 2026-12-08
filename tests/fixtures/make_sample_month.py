"""가짜 일별 실적 샘플 — 시작 연도 1월부터 기준월까지. (실제 데이터 아님)

실행: .\\.venv\\Scripts\\python.exe tests\\fixtures\\make_sample_month.py [연 월 [시작연도]]
예:   .\\.venv\\Scripts\\python.exe tests\\fixtures\\make_sample_month.py 2026 11 2024
결과: tests/fixtures/sample_daily_YYYY-MM.xlsx (YYYY-MM = 기준월)

- 시작연도 1월 ~ 기준월 평일, 하루 2~5건, 기관 13곳 (make_sample.py와 같은 기관·채권)
  → ③ 실적 비교에서 전월·전분기·전년도 대비를 볼 수 있다. (시작연도 기본값: 기준연도 - 2)
- 각 달의 데이터는 그 달 번호로 정해진다: 기준월을 바꿔 만들어도 같은 달은 같은 값.
- 기준월에만 중복 의심 1묶음 포함 (중복 확인 화면을 볼 수 있게). 읽지 못한 줄은 없음
"""

from __future__ import annotations

import calendar
import random
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).parent))
from make_sample import BONDS, INSTITUTIONS  # noqa: E402


def month_rows(year: int, month: int, with_duplicate: bool) -> list[list]:
    rng = random.Random(year * 100 + month)
    rows = []
    for d in range(1, calendar.monthrange(year, month)[1] + 1):
        day = date(year, month, d)
        if day.weekday() >= 5:
            continue
        for _ in range(rng.randint(2, 5)):
            rows.append([day, rng.choice(INSTITUTIONS), rng.choice(BONDS), rng.randrange(500_000, 30_000_000, 1000), ""])

    if with_duplicate:  # 중복 의심 1묶음 (일자·기관명·수익 같음)
        dup_day = next(r[0] for r in rows if r[0].day >= 10)
        rows.append([dup_day, "국민연금", "KTB 3.25 2034", 7_200_000, "중복"])
        rows.append([dup_day, "국민연금", "KTB 3.25 2034", 7_200_000, "중복"])
    return rows


def build_rows(year: int, base_month: int, start_year: int) -> list[list]:
    rows = []
    for y in range(start_year, year + 1):
        last = base_month if y == year else 12
        for m in range(1, last + 1):
            rows.extend(month_rows(y, m, with_duplicate=(y == year and m == base_month)))
    rows.sort(key=lambda r: r[0])
    return rows


def main() -> None:
    args = [int(a) for a in sys.argv[1:]]
    year, month = (args[0], args[1]) if len(args) >= 2 else (2026, 11)
    start_year = args[2] if len(args) >= 3 else year - 2
    out = Path(__file__).with_name(f"sample_daily_{year}-{month:02d}.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "일별실적"
    ws.append(["일자", "기관명", "채권명", "수익", "비고"])
    for row in build_rows(year, month, start_year):
        ws.append(row)
        ws.cell(ws.max_row, 1).number_format = "yyyy-mm-dd"
    wb.save(out)
    print(f"저장: {out} ({ws.max_row - 1}줄)")


if __name__ == "__main__":
    main()
