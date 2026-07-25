"""
Memory Seeder — M2 Implementation.

Responsibilities:
  - Load memory seed dataset
  - Create memories through evaluation API
  - Track created memory IDs
  - Cleanup after evaluation

memory_enabled=False: Seeder completely skipped
memory_enabled=True: Seed before execution phase
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .client import MemoryEvaluationClient
from .models import MemorySeed, MemorySeedProfile, MemorySeedResult

logger = logging.getLogger(__name__)


class MemorySeeder:
    """Seeds memories for memory-enabled evaluation runs.

    Loads seed data from JSON files, creates memories via API,
    and cleans up after evaluation completes.

    Attributes:
        api_base_url: Base URL of the Hope API.
        timeout_ms: API request timeout.
        max_retries: Number of retries on transient errors.
        _client: Lazy-initialized HTTP client.
        _created_memory_ids: Tracked memory IDs for cleanup.
    """

    def __init__(
        self,
        api_base_url: str = "http://localhost:8000",
        timeout_ms: int = 30000,
        max_retries: int = 2,
        api_key: str = "",
    ) -> None:
        self._api_base_url = api_base_url
        self._timeout_ms = timeout_ms
        self._max_retries = max_retries
        self._api_key = api_key
        self._created_memory_ids: List[str] = []

    async def seed(
        self,
        user_id: str,
        seed_path: str,
        profile_name: str = "balanced",
    ) -> MemorySeedResult:
        """Seed memories for an evaluation run.

        Args:
            user_id: User ID to seed memories for.
            seed_path: Path to the seed JSON file.
            profile_name: Profile to apply (minimal/balanced/saturated).

        Returns:
            MemorySeedResult containing seeding results.
        """
        logger.info("--- MEMORY SEED phase ---")
        logger.info("Seeding memories for user: %s", user_id)
        logger.info("Seed path: %s", seed_path)
        logger.info("Profile: %s", profile_name)

        try:
            profile = self._load_seed_profile(seed_path, profile_name)
            result = await self._apply_seed_profile(user_id, profile)
            self._created_memory_ids.extend(result.created_memory_ids)
            logger.info("SEED complete: %d L2, %d L3 memories injected",
                        result.l2_injected_count, result.l3_injected_count)
            return result
        except Exception as exc:
            logger.error("SEED failed: %s", exc)
            return MemorySeedResult(
                user_id=user_id,
                success=False,
                error_message=str(exc),
            )

    async def cleanup(self, user_id: str) -> int:
        """Clean up all seed memories created by this seeder.

        Args:
            user_id: User ID whose memories to clean up.

        Returns:
            Number of memories deleted.
        """
        if not self._created_memory_ids:
            logger.info("No seed memories to cleanup")
            return 0

        logger.info("--- MEMORY CLEANUP phase ---")
        logger.info("Cleaning up %d memories for user: %s",
                    len(self._created_memory_ids), user_id)

        deleted_count = 0
        async with MemoryEvaluationClient(
            api_base_url=self._api_base_url,
            timeout_ms=self._timeout_ms,
            max_retries=self._max_retries,
            api_key=self._api_key,
        ) as client:
            try:
                deleted_count = await client.cleanup_memories(user_id)
            except Exception as exc:
                logger.warning("Failed to cleanup memories for user %s: %s", user_id, exc)

        self._created_memory_ids.clear()
        logger.info("CLEANUP complete: %d memories deleted", deleted_count)
        return deleted_count

    def _load_seed_profile(
        self,
        seed_path: str,
        profile_name: str,
    ) -> MemorySeedProfile:
        """Load a memory seed profile from a JSON file.

        Args:
            seed_path: Path to the seed JSON file.
            profile_name: Profile name to load.

        Returns:
            MemorySeedProfile with seed data.

        Raises:
            ValueError: If seed_path is empty or file doesn't exist.
            Exception: If JSON parsing fails.
        """
        if not seed_path:
            raise ValueError("seed_path is required")

        path = Path(seed_path)
        if not path.exists():
            raise ValueError(f"Seed file not found: {seed_path}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        profiles = data.get("profiles", {})
        if profile_name not in profiles:
            raise ValueError(f"Profile '{profile_name}' not found in seed file")

        profile_data = profiles[profile_name]

        l2_seeds = [
            MemorySeed(**seed)
            for seed in profile_data.get("l2_injected", [])
        ]
        l3_seeds = [
            MemorySeed(**seed)
            for seed in profile_data.get("l3_injected", [])
        ]

        return MemorySeedProfile(
            profile_name=profile_name,
            l1_context=profile_data.get("l1_context", []),
            l2_injected=l2_seeds,
            l3_injected=l3_seeds,
        )

    async def _apply_seed_profile(
        self,
        user_id: str,
        profile: MemorySeedProfile,
    ) -> MemorySeedResult:
        """Apply a memory seed profile by creating memories via API.

        Args:
            user_id: User ID to create memories for.
            profile: MemorySeedProfile to apply.

        Returns:
            MemorySeedResult with creation results.
        """
        created_ids: List[str] = []
        l2_count = 0
        l3_count = 0

        async with MemoryEvaluationClient(
            api_base_url=self._api_base_url,
            timeout_ms=self._timeout_ms,
            max_retries=self._max_retries,
            api_key=self._api_key,
        ) as client:
            for seed in profile.l2_injected:
                try:
                    memory_id = await client.create_memory(
                        user_id=user_id,
                        content=seed.content,
                        memory_type=seed.memory_type,
                        memory_tier="temporary",
                        importance=seed.importance,
                        confidence=seed.confidence,
                        source_text=seed.source_text,
                    )
                    if memory_id:
                        created_ids.append(memory_id)
                        l2_count += 1
                except Exception as exc:
                    logger.warning("Failed to create L2 memory: %s", exc)

            for seed in profile.l3_injected:
                try:
                    memory_id = await client.create_memory(
                        user_id=user_id,
                        content=seed.content,
                        memory_type=seed.memory_type,
                        memory_tier="core",
                        importance=seed.importance,
                        confidence=seed.confidence,
                        source_text=seed.source_text,
                    )
                    if memory_id:
                        created_ids.append(memory_id)
                        l3_count += 1
                except Exception as exc:
                    logger.warning("Failed to create L3 memory: %s", exc)

        return MemorySeedResult(
            user_id=user_id,
            created_memory_ids=created_ids,
            l1_context=profile.l1_context,
            l2_injected_count=l2_count,
            l3_injected_count=l3_count,
            success=True,
        )

    @property
    def created_memory_ids(self) -> List[str]:
        """List of memory IDs created by this seeder."""
        return list(self._created_memory_ids)
