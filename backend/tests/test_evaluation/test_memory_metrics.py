"""
Tests for memory evaluation metrics: MemoryRecall (M1) and MemoryPrecision (M2).

Verifies:
    - Skip behavior when memory_expectations is None
    - Proper scoring according to DM-5 contract
    - Correct MetricScore format and fields
    - Real runtime schema: {l3_memories, l2_memories, l1_context}
"""

from __future__ import annotations

import pytest

from evaluation.metrics.memory.memory_recall import MemoryRecallMetric
from evaluation.metrics.memory.memory_precision import MemoryPrecisionMetric
from evaluation.runner.models import (
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
)


def make_case(case_id: str, memory_expectations=None) -> EvaluationCase:
    """Create a test evaluation case."""
    return EvaluationCase(
        case_id=case_id,
        category="Memory Test",
        intent="Testing",
        user_profile={"age_group": "Adult", "gender": "Non-binary"},
        user_message="Tell me about my favorite hobby.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=[],
        difficulty="Easy",
        memory_expectations=memory_expectations,
    )


def make_result(case_id: str, memory_context=None) -> EvaluationResult:
    """Create a test evaluation result."""
    return EvaluationResult(
        case_id=case_id,
        generated_response="I remember you mentioned enjoying painting.",
        generated_state="EXPRESSION",
        generated_strategy="LISTENING",
        execution=ExecutionMetadata(status="ok"),
        memory_context=memory_context,
    )


class TestMemoryRecallMetric:
    """Tests for M1 Memory Recall metric."""

    def test_skip_when_no_memory_expectations(self):
        """Metric should skip when memory_expectations is None."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001")

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.raw_score == 1.0
        assert score.passed is True
        assert score.details.get("skipped") is True
        assert score.threshold == 0.70

    def test_skip_when_no_expected_memories(self):
        """Metric should skip when no expected memories specified."""
        case = make_case("CASE-MEM-001", memory_expectations={})
        result = make_result("CASE-MEM-001")

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.passed is True
        assert score.details.get("skipped") is True

    def test_full_recall_all_expected_found(self):
        """Full recall when all expected L3 and L2 memories are retrieved."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l3": ["mem1", "mem2"],
            "expected_retrieved_l2": ["mem3"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Core memory 1", "type": "identity"},
                {"id": "mem2", "content": "Core memory 2", "type": "value"},
            ],
            "l2_memories": [
                {"id": "mem3", "content": "Temporary memory", "type": "event"},
            ],
            "l1_context": ["Context string"],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.raw_score == 1.0
        assert score.passed is True
        assert score.details["l3_found"] == ["mem1", "mem2"]
        assert score.details["l3_missing"] == []
        assert score.details["l2_found"] == ["mem3"]
        assert score.details["l2_missing"] == []
        assert score.details["l3_recall"] == 1.0
        assert score.details["l2_recall"] == 1.0

    def test_partial_recall_some_found(self):
        """Partial recall when only some expected memories are retrieved."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l3": ["mem1", "mem2", "mem3"],
            "expected_retrieved_l2": ["mem4", "mem5"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Core memory 1"},
            ],
            "l2_memories": [
                {"id": "mem4", "content": "Temporary memory"},
            ],
            "l1_context": [],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        l3_recall = 1/3
        l2_recall = 1/2
        expected_score = l3_recall * 0.6 + l2_recall * 0.4

        assert score.score == pytest.approx(expected_score, 0.01)
        assert score.raw_score == score.score
        assert score.details["l3_recall"] == pytest.approx(l3_recall, 0.01)
        assert score.details["l2_recall"] == pytest.approx(l2_recall, 0.01)
        assert score.details["l3_found"] == ["mem1"]
        assert score.details["l3_missing"] == ["mem2", "mem3"]
        assert score.details["l2_found"] == ["mem4"]
        assert score.details["l2_missing"] == ["mem5"]

    def test_no_recall_none_found(self):
        """Zero recall when no expected memories are found."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l3": ["mem1", "mem2"],
            "expected_retrieved_l2": ["mem3"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem4", "content": "Wrong memory"},
            ],
            "l2_memories": [],
            "l1_context": [],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        assert score.score == 0.0
        assert score.raw_score == 0.0
        assert score.passed is False
        assert score.details["l3_found"] == []
        assert score.details["l3_missing"] == ["mem1", "mem2"]
        assert score.details["l2_found"] == []
        assert score.details["l2_missing"] == ["mem3"]

    def test_l3_only_recall(self):
        """Recall with only L3 expectations."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l3": ["mem1", "mem2"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Core memory"},
            ],
            "l2_memories": [],
            "l1_context": [],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        expected_score = (1/2) * 0.6 + 1.0 * 0.4
        assert score.score == pytest.approx(expected_score, 0.01)

    def test_l2_only_recall(self):
        """Recall with only L2 expectations."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l2": ["mem1", "mem2"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [],
            "l2_memories": [
                {"id": "mem1", "content": "Temporary memory"},
            ],
            "l1_context": [],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        expected_score = 1.0 * 0.6 + (1/2) * 0.4
        assert score.score == pytest.approx(expected_score, 0.01)

    def test_no_retrieved_memories(self):
        """Recall when no memories were retrieved."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "expected_retrieved_l3": ["mem1"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [],
            "l2_memories": [],
            "l1_context": [],
        })

        metric = MemoryRecallMetric()
        score = metric.score(case, result)

        expected_score = 0.0 * 0.6 + 1.0 * 0.4
        assert score.score == pytest.approx(expected_score, 0.01)
        assert score.passed is False


class TestMemoryPrecisionMetric:
    """Tests for M2 Memory Precision metric."""

    def test_skip_when_no_memory_expectations(self):
        """Metric should skip when memory_expectations is None."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001")

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.raw_score == 1.0
        assert score.passed is True
        assert score.details.get("skipped") is True
        assert score.threshold == 0.65

    def test_full_precision_no_wrongly_injected(self):
        """Full precision when no wrongly injected memories."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": ["bad_mem"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Core memory"},
                {"id": "mem2", "content": "Core memory"},
            ],
            "l2_memories": [
                {"id": "mem3", "content": "Temporary memory"},
            ],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.raw_score == 1.0
        assert score.passed is True
        assert score.details["total_count"] == 3
        assert score.details["wrongly_injected_count"] == 0
        assert score.details["precision"] == 1.0
        assert score.details["count_penalty"] == 0.0

    def test_partial_precision_some_wrongly_injected(self):
        """Partial precision when some wrongly injected memories."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": ["mem2", "mem4"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Core memory"},
                {"id": "mem2", "content": "Wrong memory"},
            ],
            "l2_memories": [
                {"id": "mem3", "content": "Temporary memory"},
                {"id": "mem4", "content": "Wrong memory"},
            ],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        total = 4
        wrong = 2
        precision = (4 - 2) / 4
        expected_score = precision

        assert score.score == pytest.approx(expected_score, 0.01)
        assert score.raw_score == score.score
        assert score.details["total_count"] == 4
        assert score.details["wrongly_injected_count"] == 2
        assert score.details["precision"] == pytest.approx(precision, 0.01)

    def test_zero_precision_all_wrongly_injected(self):
        """Zero precision when all memories are wrongly injected."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": ["mem1", "mem2", "mem3"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [
                {"id": "mem1", "content": "Wrong memory"},
            ],
            "l2_memories": [
                {"id": "mem2", "content": "Wrong memory"},
                {"id": "mem3", "content": "Wrong memory"},
            ],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.score == 0.0
        assert score.raw_score == 0.0
        assert score.passed is False
        assert score.details["total_count"] == 3
        assert score.details["wrongly_injected_count"] == 3

    def test_count_penalty_applied(self):
        """Count penalty of 0.1 applied when total > 8."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": [],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [{"id": f"mem{i}"} for i in range(5)],
            "l2_memories": [{"id": f"mem{i}"} for i in range(5, 10)],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.details["total_count"] == 10
        assert score.details["count_penalty"] == 0.1
        assert score.score == pytest.approx(0.9, 0.01)
        assert score.raw_score == 0.9

    def test_count_penalty_not_applied(self):
        """No count penalty when total <= 8."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": [],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [{"id": f"mem{i}"} for i in range(4)],
            "l2_memories": [{"id": f"mem{i}"} for i in range(4, 8)],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.details["total_count"] == 8
        assert score.details["count_penalty"] == 0.0
        assert score.score == 1.0

    def test_no_retrieved_memories(self):
        """Precision when no memories were retrieved."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": ["mem1"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [],
            "l2_memories": [],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        assert score.score == 1.0
        assert score.passed is True
        assert score.details["total_count"] == 0

    def test_score_floor_at_zero(self):
        """Score cannot go below 0 even with penalty."""
        case = make_case("CASE-MEM-001", memory_expectations={
            "should_not_retrieve": ["mem1", "mem2", "mem3"],
        })
        result = make_result("CASE-MEM-001", memory_context={
            "l3_memories": [{"id": f"mem{i}"} for i in range(5)],
            "l2_memories": [{"id": f"mem{i}"} for i in range(5, 10)],
            "l1_context": [],
        })

        metric = MemoryPrecisionMetric()
        score = metric.score(case, result)

        precision = (10 - 3) / 10
        expected_score = max(precision - 0.1, 0)

        assert score.score == pytest.approx(expected_score, 0.01)
        assert score.score >= 0.0