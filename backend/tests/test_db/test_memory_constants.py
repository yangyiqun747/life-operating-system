import pytest

from db.models.memory_constants import (
    MEMORY_STATUSES,
    MEMORY_TIERS,
    MEMORY_TYPES,
    CANDIDATE_STATUSES,
    SOURCE_TIERS,
    CHANGE_TYPES,
    RETRIEVAL_STAGES,
    validate_memory_status,
    validate_memory_tier,
    validate_memory_type,
    validate_candidate_status,
    validate_source_tier,
    validate_change_type,
    validate_retrieval_stage,
    is_valid_memory_status_transition,
    is_valid_candidate_transition,
)


class TestMemoryStatusValidation:
    def test_valid_memory_statuses(self):
        for status in MEMORY_STATUSES:
            validate_memory_status(status)

    def test_invalid_memory_status(self):
        with pytest.raises(ValueError):
            validate_memory_status("invalid_status")
        with pytest.raises(ValueError):
            validate_memory_status("")
        with pytest.raises(ValueError):
            validate_memory_status(None)


class TestMemoryTierValidation:
    def test_valid_memory_tiers(self):
        for tier in MEMORY_TIERS:
            validate_memory_tier(tier)

    def test_invalid_memory_tier(self):
        with pytest.raises(ValueError):
            validate_memory_tier("invalid_tier")
        with pytest.raises(ValueError):
            validate_memory_tier("")


class TestMemoryTypeValidation:
    def test_valid_memory_types(self):
        for mem_type in MEMORY_TYPES:
            validate_memory_type(mem_type)

    def test_invalid_memory_type(self):
        with pytest.raises(ValueError):
            validate_memory_type("invalid_type")
        with pytest.raises(ValueError):
            validate_memory_type("")


class TestCandidateStatusValidation:
    def test_valid_candidate_statuses(self):
        for status in CANDIDATE_STATUSES:
            validate_candidate_status(status)

    def test_invalid_candidate_status(self):
        with pytest.raises(ValueError):
            validate_candidate_status("invalid_status")
        with pytest.raises(ValueError):
            validate_candidate_status("")


class TestSourceTierValidation:
    def test_valid_source_tiers(self):
        for tier in SOURCE_TIERS:
            validate_source_tier(tier)

    def test_invalid_source_tier(self):
        with pytest.raises(ValueError):
            validate_source_tier("invalid_tier")


class TestChangeTypeValidation:
    def test_valid_change_types(self):
        for change_type in CHANGE_TYPES:
            validate_change_type(change_type)

    def test_invalid_change_type(self):
        with pytest.raises(ValueError):
            validate_change_type("invalid_change")


class TestRetrievalStageValidation:
    def test_valid_retrieval_stages(self):
        for stage in RETRIEVAL_STAGES:
            validate_retrieval_stage(stage)

    def test_invalid_retrieval_stage(self):
        with pytest.raises(ValueError):
            validate_retrieval_stage("invalid_stage")


class TestMemoryStatusTransitions:
    def test_valid_memory_transitions(self):
        assert is_valid_memory_status_transition("active", "expired") is True
        assert is_valid_memory_status_transition("active", "archived") is True
        assert is_valid_memory_status_transition("expired", "active") is True
        assert is_valid_memory_status_transition("archived", "active") is True
        assert is_valid_memory_status_transition("active", "superseded") is True
        assert is_valid_memory_status_transition("active", "rejected") is True
        assert is_valid_memory_status_transition("expired", "archived") is False
        assert is_valid_memory_status_transition("archived", "expired") is False

    def test_invalid_memory_transitions(self):
        assert is_valid_memory_status_transition("superseded", "active") is False
        assert is_valid_memory_status_transition("rejected", "active") is False

    def test_invalid_status_values(self):
        assert is_valid_memory_status_transition("invalid", "active") is False
        assert is_valid_memory_status_transition("active", "invalid") is False


class TestCandidateStatusTransitions:
    def test_valid_candidate_transitions(self):
        assert is_valid_candidate_transition("pending_review", "auto_stored") is True
        assert is_valid_candidate_transition("pending_review", "approved") is True
        assert is_valid_candidate_transition("pending_review", "rejected") is True
        assert is_valid_candidate_transition("pending_review", "expired") is True
        assert is_valid_candidate_transition("auto_stored", "approved") is True
        assert is_valid_candidate_transition("auto_stored", "rejected") is True

    def test_invalid_candidate_transitions(self):
        assert is_valid_candidate_transition("approved", "pending_review") is False
        assert is_valid_candidate_transition("rejected", "pending_review") is False
        assert is_valid_candidate_transition("expired", "pending_review") is False
        assert is_valid_candidate_transition("approved", "rejected") is False
        assert is_valid_candidate_transition("rejected", "approved") is False


class TestConstantValues:
    def test_memory_status_values(self):
        expected = {"active", "expired", "archived", "superseded", "rejected"}
        assert set(MEMORY_STATUSES) == expected

    def test_memory_tier_values(self):
        expected = {"temporary", "core"}
        assert set(MEMORY_TIERS) == expected

    def test_memory_type_values(self):
        expected = {"identity", "value", "situation", "concern", "goal", "event", "relationship", "pattern", "growth"}
        assert set(MEMORY_TYPES) == expected

    def test_candidate_status_values(self):
        expected = {"pending_review", "auto_stored", "approved", "rejected", "expired"}
        assert set(CANDIDATE_STATUSES) == expected

    def test_source_tier_values(self):
        expected = {"conversation", "temporary_upgrade", "user_created", "reflection"}
        assert set(SOURCE_TIERS) == expected

    def test_change_type_values(self):
        expected = {"created", "updated", "superseded", "status_changed", "user_edited", "deleted", "importance_changed", "tier_changed"}
        assert set(CHANGE_TYPES) == expected

    def test_retrieval_stage_values(self):
        expected = {"ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH", "RETURN", "SAFETY"}
        assert set(RETRIEVAL_STAGES) == expected
