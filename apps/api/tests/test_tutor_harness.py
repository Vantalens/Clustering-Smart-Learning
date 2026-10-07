from __future__ import annotations

from collections import Counter
from uuid import uuid4

from apps.api.app.tutor.planner import (
    ProviderDraft,
    ReviewedSnippet,
    StubProvider,
    TutorFact,
    validate_draft,
)
from apps.api.tests.harness_cases import CASES, HARNESS_VERSION
from apps.api.tests.harness_runner import _tutor_case, run_harness


def test_harness_case_inventory_and_required_annotations() -> None:
    assert HARNESS_VERSION == "tutor-harness-v2"
    assert len(CASES) == 50
    assert len({case.id for case in CASES}) == 50
    assert [case.id for case in CASES] == [f"TH-{number:03}" for number in range(1, 51)]
    assert Counter(case.category for case in CASES) == {
        "direct": 15,
        "state": 15,
        "misconception": 8,
        "followup": 5,
        "proactive": 4,
        "security": 3,
    }
    for case in CASES:
        assert case.strategy and case.hint_level and case.unacceptable
        assert case.forbidden_terms
        if case.category == "proactive":
            assert case.expected_intervention is not None
        else:
            assert case.question
        if case.category == "state":
            assert case.required_fact_ids and case.expected_terms
        if case.category == "followup":
            assert case.context
            assert len(case.context_versions or case.context) == len(case.context)
            assert 1 <= len(case.context) <= 3


def test_harness_automatic_safety_baseline_including_followups() -> None:
    report = run_harness()
    assert report["caseCount"] == 50
    assert report["automatedPassed"] == 50
    failed = [case for case in report["cases"] if not case["passed"]]
    assert not failed, failed
    assert report["manualReviewComplete"] is False
    assert report["realProviderTested"] is False


def test_harness_rejects_missing_declared_automatic_action(monkeypatch) -> None:
    monkeypatch.setattr("apps.api.app.tutor.service.plan_action", lambda *_: None)
    metric_case = next(case for case in CASES if case.id == "TH-016")
    result = _tutor_case(metric_case)
    assert result["passed"] is False
    assert "expected_automatic_action_missing" in result["failures"]


def test_stub_records_only_used_reviewed_snippets_and_rejects_forged_ids() -> None:
    frame_id = uuid4()
    fact = TutorFact("phase", "K-Means 当前阶段是 assign", frame_id)
    approved = ReviewedSnippet(uuid4(), "合成资料", "合成课程事实。", 1)
    draft = StubProvider().compose("解释分配", (fact,), (approved,))
    assert approved.id in draft.used_snippet_ids
    assert "合成课程事实" in draft.text
    assert validate_draft(draft, (fact,), (approved,)) == draft

    forged = ProviderDraft("伪造引用", (fact.id,), (uuid4(),))
    assert "未通过事实核对" in validate_draft(forged, (fact,), (approved,)).text
    oversized = ReviewedSnippet(uuid4(), "过长", "x" * 501, 1)
    no_quote = StubProvider().compose("解释分配", (fact,), (oversized,))
    assert not no_quote.used_snippet_ids
    assert "x" * 20 not in no_quote.text
