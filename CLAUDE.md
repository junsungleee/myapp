# CLAUDE.md — 개발 원칙

이 파일은 작업을 시작하기 전에 매번 읽는다.

## 0. 작업 시작·종료 규칙

- 매 개발을 다시 시작할 때 `current_status.md`를 먼저 읽고 시작한다.
- 업데이트가 필요할 때마다 `current_status.md`를 업데이트한다. (단계 완료, 진행 중 작업 변경, 새 이슈 발견 시)
- 요구사항의 기준은 `PRD.md`다. PRD와 다르게 구현해야 할 일이 생기면 코드를 쓰기 전에 사용자에게 먼저 묻는다.

## 1. 기술 스택

| 구분 | 사용 |
|---|---|
| 언어 | Python 3.11+ |
| 화면 | Streamlit (탭 3개) |
| 데이터 처리 | pandas, openpyxl |
| 그래프 | Plotly (워드 보고서용 그림 변환: kaleido) |
| 워드 | python-docx (F9 보고서) |
| DB | SQLite (`data/app.db`): 기관 목록, 누적 실적(F10) 저장 |
| AI | Anthropic Claude API: F4 새 기관 성격 제안에서만 사용 |
| 설정 | `.env` (`ANTHROPIC_API_KEY`, `CLAUDE_MODEL`) — python-dotenv로 읽음 |

## 2. 폴더 구조

```
app.py               # Streamlit 진입점, 탭 구성
core/
  loader.py          # F1 엑셀 읽기·검증
  duplicates.py      # F2 중복 묶기
  classify.py        # F3 규칙 분류
  ai_suggest.py      # F4 Claude API 호출
  report.py          # F5 보고표, F6 검증
  export.py          # F7 엑셀 생성
  compare.py         # F8 비교 계산
  word_report.py     # F9 워드 보고서
  history.py         # F10 저장된 실적 + 이번 파일 합치기
  institution.py     # F11 신규·이탈 기관, 집중도
db.py                # SQLite 연결·institutions 테이블
config.py            # .env 로딩 (BOM 무시)
data/                # app.db 저장 위치 (git 제외)
tests/               # 규칙 함수 테스트
```

## 3. 코딩 규칙

- 계산 로직은 `core/`에 순수 함수로 작성하고, `app.py`에는 화면만 둔다.
- 기관성격 규칙(F3), 중복 기준(F2), 비교 기간(F8)은 PRD 4장의 문구를 그대로 따른다.
- 금액은 원본 숫자를 그대로 사용한다. 반올림이나 단위 변환을 하지 않는다.
- 화면 문구, 오류 메시지, 주석은 한국어로 쓴다.
- 규칙 함수(F2, F3, F5, F6, F8)마다 `tests/`에 최소 한 개씩 테스트를 둔다.

## 4. 가드레일

- PRD에 없는 기능을 추가하지 않는다. "Not in v1" 항목도 만들지 않는다.
- 화면은 3개를 넘기지 않는다.
- AI는 F4에서만 호출한다. 집계·합계·분류 규칙에 AI를 쓰지 않는다.
- 업로드한 원본 파일을 수정하거나 덮어쓰지 않는다.
- 중복 줄은 자동으로 지우지 않는다. 항상 사용자 확인을 거친다.
- 새 기관은 사용자 확인 없이 DB에 저장하지 않는다.
- `.env`, `data/app.db`, 실제 실적 파일은 git에 올리지 않는다. (`.gitignore`에 등록)
- API 키를 코드나 로그에 출력하지 않는다.

## 5. 파일 인코딩

- `.env`를 읽을 때 BOM은 무시한다. (`encoding="utf-8-sig"`)
- 모든 설정·JSON·md 파일은 BOM 없는 UTF-8로 저장한다.
