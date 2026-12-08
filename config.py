"""설정 로딩: 프로젝트 폴더의 .env를 읽는다.

- .env는 BOM이 있어도 읽히도록 utf-8-sig로 연다.
- API 키 값은 절대 출력하거나 로그에 남기지 않는다.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "app.db"

DEFAULT_MODEL = "claude-sonnet-5-5"


def load_env(env_path: Path = ENV_PATH) -> None:
    """.env 값을 환경변수에 넣는다. 이미 설정된 환경변수는 덮어쓰지 않는다."""
    if not env_path.exists():
        return
    values = dotenv_values(env_path, encoding="utf-8-sig")
    for key, value in values.items():
        if value is not None and key not in os.environ:
            os.environ[key] = value


def get_api_key() -> str | None:
    """Anthropic API 키. 없으면 None (F4에서 'AI 제안 실패'로 처리)."""
    load_env()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return key or None


def get_model() -> str:
    """사용할 Claude 모델 이름. 없으면 기본값."""
    load_env()
    return os.environ.get("CLAUDE_MODEL", "").strip() or DEFAULT_MODEL
