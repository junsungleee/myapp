"""F4 새 기관 제안 테스트 (실제 API는 호출하지 않는다)."""

import json
from types import SimpleNamespace

from core.ai_suggest import AI_FAILED_TEXT, suggest_new_institutions


class FakeClient:
    """client.beta.messages.create 를 흉내 낸다."""

    def __init__(self, payload=None, stop_reason="end_turn", error=None):
        self.calls = []
        self._payload = payload
        self._stop_reason = stop_reason
        self._error = error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        block = SimpleNamespace(type="text", text=json.dumps(self._payload, ensure_ascii=False))
        return SimpleNamespace(stop_reason=self._stop_reason, content=[block])


KNOWN = {"D생명": "기관", "A증권 채권상품": "리테일"}
NAMES = ["G증권 신탁", "Gamma Partners", "H캐피탈", "I저축은행"]


def test_규칙_1_4는_AI_안_부르고_규칙5만_한번에_묻는다():
    client = FakeClient(
        {
            "suggestions": [
                {"name": "H캐피탈", "similar": "D생명", "category": "기관", "reason": "국내 금융회사"},
                {"name": "I저축은행", "similar": "", "category": "리테일", "reason": "개인 고객 중심"},
            ]
        }
    )
    result = {s.name: s for s in suggest_new_institutions(NAMES, KNOWN, client, "test-model")}

    assert len(client.calls) == 1
    prompt = client.calls[0]["messages"][0]["content"]
    assert "H캐피탈" in prompt and "I저축은행" in prompt and "Gamma Partners" not in prompt
    assert "D생명: 기관" in prompt

    assert (result["G증권 신탁"].category, result["G증권 신탁"].by_ai) == ("커스터디", False)
    assert result["Gamma Partners"].category == "해외기관"
    assert result["H캐피탈"].category == "기관" and "D생명" in result["H캐피탈"].basis
    assert result["I저축은행"].category == "리테일" and not result["I저축은행"].ai_failed


def test_API_오류면_기관_AI제안실패():
    import anthropic

    client = FakeClient(error=anthropic.APIConnectionError(request=None))
    result = {s.name: s for s in suggest_new_institutions(NAMES, KNOWN, client, "m")}
    assert result["H캐피탈"].category == "기관"
    assert result["H캐피탈"].ai_failed and result["H캐피탈"].basis == AI_FAILED_TEXT
    assert not result["G증권 신탁"].ai_failed  # 규칙 결과는 그대로


def test_키_없으면_호출없이_실패표시():
    result = {s.name: s for s in suggest_new_institutions(NAMES, KNOWN, None, "m")}
    assert result["I저축은행"].ai_failed


def test_응답에서_빠진_기관과_거절은_실패표시():
    client = FakeClient({"suggestions": [{"name": "H캐피탈", "similar": "", "category": "기관", "reason": "x"}]})
    result = {s.name: s for s in suggest_new_institutions(NAMES, KNOWN, client, "m")}
    assert not result["H캐피탈"].ai_failed and result["I저축은행"].ai_failed

    refused = FakeClient({"suggestions": []}, stop_reason="refusal")
    result = {s.name: s for s in suggest_new_institutions(NAMES, KNOWN, refused, "m")}
    assert result["H캐피탈"].ai_failed


def test_규칙5_기관이_없으면_호출_안_함():
    client = FakeClient({"suggestions": []})
    suggest_new_institutions(["G증권 신탁"], KNOWN, client, "m")
    assert client.calls == []
