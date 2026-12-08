""".env 로딩 테스트: BOM이 있어도 키 이름이 깨지지 않아야 한다."""

import config


def test_BOM_있는_env도_읽음(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_bytes("﻿ANTHROPIC_API_KEY=test-key\nCLAUDE_MODEL=test-model\n".encode("utf-8"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)

    config.load_env(env)

    import os
    assert os.environ["ANTHROPIC_API_KEY"] == "test-key"
    assert os.environ["CLAUDE_MODEL"] == "test-model"


def test_모델_기본값(monkeypatch):
    monkeypatch.setattr(config, "load_env", lambda *a, **k: None)
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    assert config.get_model() == config.DEFAULT_MODEL
