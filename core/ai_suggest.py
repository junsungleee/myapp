"""F4 새 기관 성격 제안 (AI 사용).

- 규칙 1~4에 해당하는 새 기관: 규칙 결과를 제안한다. (AI 호출 안 함)
- 규칙 5("그 외")에 해당하는 새 기관: Claude API에 새 기관명과 기존 기관 목록(기관명·성격)을
  보내 가장 비슷한 기존 기관, 제안 성격, 한 줄 이유를 받는다.
  (여러 기관을 한 번의 호출로 묻는다.)
- AI 호출이 실패하면 제안 성격은 "기관"(규칙 5 기본값), 근거는 "AI 제안 실패 — 직접 선택해주세요".
- API 키는 출력하거나 로그에 남기지 않는다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from core.classify import CATEGORIES, OTHER_RULE, classify_by_rule

AI_FAILED_TEXT = "AI 제안 실패 — 직접 선택해주세요"
DEFAULT_CATEGORY = "기관"

_SYSTEM = (
    "당신은 증권사 해외채권 영업부서의 실적 분류를 돕는다. "
    "거래 상대 기관의 '기관성격'을 다음 4종 중 하나로 제안한다: 리테일, 기관, 해외기관, 커스터디. "
    "리테일은 개인 고객 대상 채권상품 판매 채널, 기관은 국내 연기금·보험·운용사·은행 등 국내 기관투자자, "
    "해외기관은 해외 소재 기관, 커스터디는 신탁·수탁 계정이다. "
    "기존 기관 목록에서 이름이나 업종이 가장 비슷한 기관을 하나 고르고, 그 기관의 성격을 참고해 제안한다. "
    "비슷한 기존 기관이 없으면 similar를 빈 문자열로 둔다. 이유는 한국어 한 문장으로 짧게 쓴다."
)

_SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "similar": {"type": "string"},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "reason": {"type": "string"},
                },
                "required": ["name", "similar", "category", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["suggestions"],
    "additionalProperties": False,
}


@dataclass
class Suggestion:
    name: str
    category: str
    basis: str  # 화면의 "제안 근거" 칸
    ai_failed: bool = False
    by_ai: bool = False


def _failed(name: str) -> Suggestion:
    return Suggestion(name, DEFAULT_CATEGORY, AI_FAILED_TEXT, ai_failed=True, by_ai=True)


def _build_prompt(names: list[str], known: dict[str, str]) -> str:
    known_lines = "\n".join(f"- {n}: {c}" for n, c in sorted(known.items())) or "(없음)"
    new_lines = "\n".join(f"- {n}" for n in names)
    return (
        f"기존 기관 목록 (기관명: 성격)\n{known_lines}\n\n"
        f"새 기관명 (각각 하나씩 제안해 주세요)\n{new_lines}"
    )


def ask_claude(names: list[str], known: dict[str, str], client, model: str) -> dict[str, Suggestion]:
    """규칙 5 새 기관들의 성격을 Claude에 묻는다. 실패한 기관은 실패 표시로 돌려준다."""
    if not names:
        return {}
    if client is None:
        return {n: _failed(n) for n in names}

    import anthropic

    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=_SYSTEM,
            messages=[{"role": "user", "content": _build_prompt(names, known)}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": _SCHEMA}},
        )
    except anthropic.AnthropicError:
        return {n: _failed(n) for n in names}

    if response.stop_reason != "end_turn":  # refusal, max_tokens 등
        return {n: _failed(n) for n in names}

    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        items = json.loads(text)["suggestions"]
    except (ValueError, KeyError, TypeError):
        return {n: _failed(n) for n in names}

    result: dict[str, Suggestion] = {}
    for item in items:
        name = str(item.get("name", "")).strip()
        category = item.get("category")
        if name not in names or category not in CATEGORIES:
            continue
        similar = str(item.get("similar", "")).strip()
        reason = str(item.get("reason", "")).strip()
        basis = f"AI: 비슷한 기존 기관 '{similar}' — {reason}" if similar else f"AI: {reason}"
        result[name] = Suggestion(name, category, basis, by_ai=True)
    for name in names:
        result.setdefault(name, _failed(name))
    return result


def make_client(api_key: str | None):
    """API 키가 없으면 None (→ AI 제안 실패로 표시)."""
    if not api_key:
        return None
    import anthropic

    return anthropic.Anthropic(api_key=api_key, timeout=60.0)


def suggest_new_institutions(
    new_names: list[str], known: dict[str, str], client, model: str
) -> list[Suggestion]:
    """새 기관마다 제안 성격과 근거. 규칙 1~4는 규칙 결과, 규칙 5만 AI."""
    rule_results = {n: classify_by_rule(n) for n in new_names}
    ai_names = [n for n, r in rule_results.items() if r.rule_no == OTHER_RULE]
    ai_results = ask_claude(ai_names, known, client, model)

    suggestions = []
    for name in new_names:
        rule = rule_results[name]
        if rule.rule_no == OTHER_RULE:
            suggestions.append(ai_results[name])
        else:
            suggestions.append(Suggestion(name, rule.category, rule.label))
    return suggestions
