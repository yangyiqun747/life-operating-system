MEMORY_STATUSES = [
    "active",
    "expired",
    "archived",
    "superseded",
    "rejected",
]

MEMORY_TIERS = [
    "temporary",
    "core",
]

MEMORY_TYPES = [
    "identity",
    "value",
    "situation",
    "concern",
    "goal",
    "event",
    "relationship",
    "pattern",
    "growth",
]

CANDIDATE_STATUSES = [
    "pending_review",
    "auto_stored",
    "approved",
    "rejected",
    "expired",
]

SOURCE_TIERS = [
    "conversation",
    "temporary_upgrade",
    "user_created",
    "reflection",
]

CHANGE_TYPES = [
    "created",
    "updated",
    "superseded",
    "status_changed",
    "user_edited",
    "deleted",
    "importance_changed",
    "tier_changed",
]

RETRIEVAL_STAGES = [
    "ARRIVAL",
    "EXPRESSION",
    "UNDERSTANDING",
    "REFLECTION",
    "GROWTH",
    "RETURN",
    "SAFETY",
]

INVALID_MEMORY_TRANSITIONS = [
    ("superseded", "active"),
    ("rejected", "active"),
    ("archived", "expired"),
    ("expired", "archived"),
]

INVALID_CANDIDATE_TRANSITIONS = [
    ("approved", "pending_review"),
    ("rejected", "pending_review"),
    ("expired", "pending_review"),
    ("approved", "rejected"),
    ("rejected", "approved"),
]


def validate_memory_status(value: str) -> None:
    if value not in MEMORY_STATUSES:
        raise ValueError(f"Invalid memory status: {value!r}. Must be one of {MEMORY_STATUSES}")


def validate_memory_tier(value: str) -> None:
    if value not in MEMORY_TIERS:
        raise ValueError(f"Invalid memory tier: {value!r}. Must be one of {MEMORY_TIERS}")


def validate_memory_type(value: str) -> None:
    if value not in MEMORY_TYPES:
        raise ValueError(f"Invalid memory type: {value!r}. Must be one of {MEMORY_TYPES}")


def validate_candidate_status(value: str) -> None:
    if value not in CANDIDATE_STATUSES:
        raise ValueError(f"Invalid candidate status: {value!r}. Must be one of {CANDIDATE_STATUSES}")


def validate_source_tier(value: str) -> None:
    if value not in SOURCE_TIERS:
        raise ValueError(f"Invalid source tier: {value!r}. Must be one of {SOURCE_TIERS}")


def validate_change_type(value: str) -> None:
    if value not in CHANGE_TYPES:
        raise ValueError(f"Invalid change type: {value!r}. Must be one of {CHANGE_TYPES}")


def validate_retrieval_stage(value: str) -> None:
    if value not in RETRIEVAL_STAGES:
        raise ValueError(f"Invalid retrieval stage: {value!r}. Must be one of {RETRIEVAL_STAGES}")


def is_valid_memory_status_transition(from_status: str, to_status: str) -> bool:
    if (from_status, to_status) in INVALID_MEMORY_TRANSITIONS:
        return False
    return from_status in MEMORY_STATUSES and to_status in MEMORY_STATUSES


def is_valid_candidate_transition(from_status: str, to_status: str) -> bool:
    if (from_status, to_status) in INVALID_CANDIDATE_TRANSITIONS:
        return False
    return from_status in CANDIDATE_STATUSES and to_status in CANDIDATE_STATUSES