"""F3 기관성격 규칙 테스트."""

import pytest

from core.classify import classify, classify_by_rule, find_new_institutions


@pytest.mark.parametrize(
    "name, category, rule_no",
    [
        ("E은행 신탁", "커스터디", 1),
        ("A증권 채권상품", "리테일", 2),
        ("C자산운용 FICC", "기관", 3),
        ("Alpha Capital", "해외기관", 4),
        ("BETA-1 Fund", "해외기관", 4),
        ("국민연금", "기관", 5),
        ("KB손해보험", "기관", 5),  # 한글이 있으면 규칙 4 아님
        ("12345", "기관", 5),  # 영문 없음
        ("ABC FICC", "기관", 3),  # 규칙 3이 규칙 4보다 먼저
        ("ABC 신탁", "커스터디", 1),
        ("신탁은행", "기관", 5),  # '신탁'으로 끝나지 않음
    ],
)
def test_규칙_순서(name, category, rule_no):
    result = classify_by_rule(name)
    assert (result.category, result.rule_no) == (category, rule_no)


def test_DB_성격_우선():
    known = {"E은행 신탁": "기관"}
    assert classify("E은행 신탁", known) == "기관"
    assert classify("F증권 신탁", known) == "커스터디"


def test_새_기관_찾기():
    assert find_new_institutions(["국민연금", " D생명 ", "국민연금", "Alpha"], {"국민연금": "기관"}) == ["Alpha", "D생명"]
