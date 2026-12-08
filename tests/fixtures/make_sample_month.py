"""가짜 일별 실적 샘플 — 1개월치. (실제 데이터 아님)

실행: .\\.venv\\Scripts\\python.exe tests\\fixtures\\make_sample_month.py [연 월]
예:   .\\.venv\\Scripts\\python.exe tests\\fixtures\\make_sample_month.py 2026 11
결과: tests/fixtures/sample_daily_YYYY-MM.xlsx

- 해당 월 평일, 하루 2~5건, 기관 13곳 (make_sample.py와 같은 기관·채권)
- 중복 의심 1묶음 포함 (중복 확인 화면을 볼 수 있게). 읽지 못한 줄은 없음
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


def build_rows(year: int, month: int) -> list[list]:
    rng = random.Random(year * 100 + month)
    rows = []
    for d in range(1, calendar.monthrange(year, month)[1] + 1):
        day = date(year, month, d)
        if day.weekday() >= 5:
            continue
        for _ in range(rng.randint(2, 5)):
            rows.append([day, rng.choice(INSTITUTIONS), rng.choice(BONDS), rng.randrange(500_000, 30_000_000, 1000), ""])

    # 중복 의심 1묶음 (일자·기관명·수익 같음)
    dup_day = next(r[0] for r in rows if r[0].day >= 10)
    rows.append([dup_day, "국민연금", "KTB 3.25 2034", 7_200_000, "중복"])
    rows.append([dup_day, "국민연금", "KTB 3.25 2034", 7_200_000, "중복"])

    rows.sort(key=lambda r: r[0])
    return rows


def main() -> None:
    year, month = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) == 3 else (2026, 11)
    out = Path(__file__).with_name(f"sample_daily_{year}-{month:02d}.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "일별실적"
    ws.append(["일자", "기관명", "채권명", "수익", "비고"])
    for row in build_rows(year, month):
        ws.append(row)
        ws.cell(ws.max_row, 1).number_format = "yyyy-mm-dd"
    wb.save(out)
    print(f"저장: {out} ({ws.max_row - 1}줄)")


if __name__ == "__main__":
    main()
