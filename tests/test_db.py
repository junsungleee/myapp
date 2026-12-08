"""기관 목록 DB 읽기·쓰기 테스트 (임시 DB 사용, 실제 data/app.db는 건드리지 않는다)."""

import pytest

import db


def test_빈_DB는_빈_목록(tmp_path):
    assert db.get_all_institutions(tmp_path / "t.db") == {}


def test_저장_후_읽기(tmp_path):
    path = tmp_path / "t.db"
    db.save_institutions([("국민연금", "기관"), ("ABC Capital", "해외기관")], path)
    db.save_institution("  하나은행 신탁  ", "커스터디", path)  # 앞뒤 공백 제거
    assert db.get_all_institutions(path) == {
        "ABC Capital": "해외기관",
        "국민연금": "기관",
        "하나은행 신탁": "커스터디",
    }


def test_같은_기관은_성격_갱신(tmp_path):
    path = tmp_path / "t.db"
    db.save_institution("국민연금", "기관", path)
    db.save_institution("국민연금", "리테일", path)
    assert db.get_all_institutions(path) == {"국민연금": "리테일"}


def test_잘못된_성격은_저장_안_함(tmp_path):
    path = tmp_path / "t.db"
    with pytest.raises(ValueError):
        db.save_institutions([("국민연금", "기관"), ("X", "없는성격")], path)
    assert db.get_all_institutions(path) == {}
