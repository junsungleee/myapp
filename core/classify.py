"""F3 기관성격 규칙 분류.

위에서부터 먼저 맞는 규칙을 적용한다.
  1. 기관명이 "신탁"으로 끝남 → 커스터디
  2. 기관명이 "채권상품"으로 끝남 → 리테일
  3. 기관명이 "FICC"로 끝남 → 기관
  4. 기관명에 한글이 없고 영문 알파벳이 있음 → 해외기관
  5. 그 외 → 기관
기관 목록(DB)에 이미 저장된 기관은 저장된 성격을 우선 사용한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

CATEGORIES = ("리테일", "기관", "해외기관", "커스터디")
REPORT_ORDER = ["리테일", "기관", "해외기관", "커스터디"]

_HANGUL = re.compile(r"[가-힣ㄱ-ㆎᄀ-ᇿ]")
_ALPHA = re.compile(r"[A-Za-z]")

OTHER_RULE = 5


@dataclass(frozen=True)
class RuleResult:
    category: str
    rule_no: int
    rule_text: str

    @property
    def label(self) -> str:
        return f"규칙 {self.rule_no}: {self.rule_text}"


def classify_by_rule(name: str) -> RuleResult:
    name = str(name).strip()
    if name.endswith("신탁"):
        return RuleResult("커스터디", 1, "'신탁'으로 끝남")
    if name.endswith("채권상품"):
        return RuleResult("리테일", 2, "'채권상품'으로 끝남")
    if name.endswith("FICC"):
        return RuleResult("기관", 3, "'FICC'로 끝남")
    if not _HANGUL.search(name) and _ALPHA.search(name):
        return RuleResult("해외기관", 4, "한글 없이 영문")
    return RuleResult("기관", OTHER_RULE, "그 외")


def classify(name: str, known: dict[str, str]) -> str:
    """기관 목록에 있으면 저장된 성격, 없으면 규칙 결과."""
    name = str(name).strip()
    if name in known:
        return known[name]
    return classify_by_rule(name).category


def find_new_institutions(names: Iterable[str], known: dict[str, str]) -> list[str]:
    """기관 목록(DB)에 없는 기관명(중복 없이, 가나다순)."""
    return sorted({str(n).strip() for n in names} - set(known))
