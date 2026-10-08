from __future__ import annotations

import json
from uuid import uuid4

import pytest

from apps.api.app.main import _tutor_provider
from apps.api.app.tutor.deepseek import DeepSeekAdapter, DeepSeekProviderError
from apps.api.app.tutor.planner import ReviewedSnippet, StubProvider, TutorFact


def _response(
    fact_ids: list[str],
    snippet_ids: list[str],
    *,
    finish_reason: str = "stop",
    model: str = "deepseek-flash",
) -> bytes:
    return json.dumps(
        {
            "model": model,
            "choices": [
                {
                    "finish_reason": finish_reason,
                    "message": {
                        "content": json.dumps(
                            {"fact_ids": fact_ids, "snippet_ids": snippet_ids}
                        )
                    },
                }
            ],
            "usage": {"prompt_tokens": 48, "completion_tokens": 12},
        }
    ).encode()


def test_deepseek_selects_only_bounded_evidence_and_records_usage() -> None:
    fact = TutorFact("sse", "当前 SSE 为 2.5", uuid4())
    snippet = ReviewedSnippet(uuid4(), "已审核材料", "SSE 是平方误差和。", 3)
    requests = []

    def transport(request, timeout):
        requests.append((request, timeout))
        return _response(["F0"], ["S0"])

    adapter = DeepSeekAdapter("synthetic-test-key", transport=transport)
    draft = adapter.compose("解释 SSE", (fact,), (snippet,))
    assert draft.text == (
        "根据已审核资料《已审核材料》：SSE 是平方误差和。 "
        "当前实验帧可核验：当前 SSE 为 2.5。"
    )
    assert draft.used_fact_ids == ("sse",)
    assert draft.used_snippet_ids == (snippet.id,)
    assert (draft.input_tokens, draft.output_tokens, draft.model) == (48, 12, "deepseek-flash")
    request, timeout = requests[0]
    assert request.full_url == "https://api.deepseek.com/chat/completions"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer synthetic-test-key"
    assert timeout == 10
    sent = json.loads(request.data)
    assert sent["model"] == "deepseek-flash"
    assert sent["thinking"] == {"type": "disabled"}
    assert sent["response_format"] == {"type": "json_object"}
    material = json.loads(sent["messages"][1]["content"])
    assert material["facts"] == [{"id": "F0", "text": fact.text}]
    assert material["snippets"] == [
        {"id": "S0", "title": snippet.title, "body": snippet.body}
    ]
    assert str(snippet.id) not in request.data.decode()
    assert str(fact.frame_id) not in request.data.decode()


@pytest.mark.parametrize(
    "response",
    [
        _response(["unknown"], []),
        _response(["F0", "F0"], []),
        _response(["F0"], [], finish_reason="length"),
        _response(["F0"], [], model="wrong-model"),
        b'{"choices":[],"model":"deepseek-flash"}',
        b"not-json",
    ],
)
def test_deepseek_rejects_unverified_or_truncated_responses(response: bytes) -> None:
    adapter = DeepSeekAdapter("synthetic-test-key", transport=lambda *_: response)
    fact = TutorFact("phase", "当前阶段是 assignment", uuid4())
    with pytest.raises(DeepSeekProviderError, match="schema validation") as error:
        adapter.compose("解释当前阶段", (fact,), ())
    assert "synthetic-test-key" not in str(error.value)


def test_deepseek_keeps_available_usage_when_selection_is_invalid() -> None:
    adapter = DeepSeekAdapter(
        "synthetic-test-key", transport=lambda *_: _response(["unknown"], [])
    )
    fact = TutorFact("phase", "当前阶段是 assignment", uuid4())
    with pytest.raises(DeepSeekProviderError) as error:
        adapter.compose("解释当前阶段", (fact,), ())
    assert (error.value.input_tokens, error.value.output_tokens, error.value.model) == (
        48,
        12,
        "deepseek-flash",
    )


def test_deepseek_skips_network_without_eligible_evidence() -> None:
    adapter = DeepSeekAdapter(
        "synthetic-test-key", transport=lambda *_: pytest.fail("unexpected network call")
    )
    oversized = ReviewedSnippet(uuid4(), "long", "x" * 501, 1)
    draft = adapter.compose("解释当前阶段", (), (oversized,))
    assert "不足" in draft.text
    assert draft.model is None


def test_deepseek_configuration_is_off_by_default_and_local_synthetic_only(monkeypatch) -> None:
    monkeypatch.delenv("TUTOR_PROVIDER", raising=False)
    assert type(_tutor_provider("local")) is StubProvider
    monkeypatch.setenv("TUTOR_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_SYNTHETIC_ONLY", "1")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("DEEPSEEK_TEST_USER_IDS", str(uuid4()))
    assert type(_tutor_provider("local")) is DeepSeekAdapter
    with pytest.raises(RuntimeError, match="local synthetic"):
        _tutor_provider("rc")
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    with pytest.raises(RuntimeError, match="configuration"):
        _tutor_provider("local")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-key")
    monkeypatch.delenv("DEEPSEEK_TEST_USER_IDS")
    with pytest.raises(RuntimeError, match="configuration"):
        _tutor_provider("local")


def test_deepseek_local_test_call_limit_is_consumed_before_transport() -> None:
    requests = []

    def transport(request, timeout):
        requests.append((request, timeout))
        return _response(["F0"], [])

    adapter = DeepSeekAdapter(
        "synthetic-test-key", transport=transport, test_call_limit=1
    )
    fact = TutorFact("phase", "当前阶段是 assignment", uuid4())
    assert adapter.compose("解释当前阶段", (fact,), ()).model == "deepseek-flash"
    with pytest.raises(DeepSeekProviderError, match="test call limit"):
        adapter.compose("再解释一次", (fact,), ())
    assert len(requests) == 1


def test_deepseek_limits_model_and_output_configuration() -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        DeepSeekAdapter("synthetic-test-key", model="unlisted-model")
    with pytest.raises(ValueError, match="output limit"):
        DeepSeekAdapter("synthetic-test-key", max_output_tokens=2048)
