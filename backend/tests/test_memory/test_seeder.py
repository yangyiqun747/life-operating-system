"""
Memory Seeder unit tests — M2 Implementation.

Tests:
  - test_memory_seeder_loads_seed
  - test_memory_seed_disabled
  - test_memory_seed_creates_memories
  - test_cleanup_seed_memories
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, mock_open, MagicMock

from evaluation.memory.models import MemorySeed, MemorySeedProfile, MemorySeedResult
from evaluation.memory.seeder import MemorySeeder


class TestMemorySeederLoadsSeed:
    """T-MEM-1: Seeder correctly loads seed profiles from JSON."""

    def test_load_seed_profile_balanced(self):
        """Load balanced profile from seed file."""
        seed_content = json.dumps({
            "profiles": {
                "balanced": {
                    "l1_context": ["context1", "context2"],
                    "l2_injected": [
                        {"content": "temp memory", "memory_type": "event", "memory_tier": "temporary"}
                    ],
                    "l3_injected": [
                        {"content": "core memory", "memory_type": "identity", "memory_tier": "core"}
                    ]
                }
            }
        })

        with patch("builtins.open", mock_open(read_data=seed_content)):
            with patch("evaluation.memory.seeder.Path.exists", return_value=True):
                seeder = MemorySeeder()
                profile = seeder._load_seed_profile("test_seed.json", "balanced")

        assert profile.profile_name == "balanced"
        assert len(profile.l1_context) == 2
        assert len(profile.l2_injected) == 1
        assert len(profile.l3_injected) == 1
        assert profile.l2_injected[0].content == "temp memory"
        assert profile.l3_injected[0].content == "core memory"

    def test_load_seed_profile_empty_path_raises(self):
        """Empty seed path raises ValueError."""
        seeder = MemorySeeder()
        with pytest.raises(ValueError, match="seed_path is required"):
            seeder._load_seed_profile("", "balanced")

    def test_load_seed_profile_nonexistent_file_raises(self):
        """Nonexistent seed file raises ValueError."""
        seeder = MemorySeeder()
        with pytest.raises(ValueError, match="not found"):
            seeder._load_seed_profile("/nonexistent/path.json", "balanced")

    def test_load_seed_profile_nonexistent_profile_raises(self):
        """Nonexistent profile raises ValueError."""
        seed_content = json.dumps({
            "profiles": {"balanced": {}}
        })

        with patch("builtins.open", mock_open(read_data=seed_content)):
            seeder = MemorySeeder()
            with pytest.raises(ValueError, match="not found"):
                seeder._load_seed_profile("test_seed.json", "nonexistent")


class TestMemorySeedDisabled:
    """T-MEM-2: Seeder is skipped when memory_enabled=False."""

    @pytest.mark.asyncio
    async def test_seed_disabled_when_not_enabled(self):
        """Seeder does nothing when memory_enabled=False in pipeline."""
        from evaluation.runner.pipeline import EvaluationPipeline
        from evaluation.runner.pipeline import RunnerConfig

        config = RunnerConfig(
            dataset_path="tests/fixtures/sample_dataset.json",
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)

        await pipeline._seed()

        assert pipeline._memory_seeder is None


class TestMemorySeedCreatesMemories:
    """T-MEM-3: Seeder creates memories via API client."""

    @pytest.mark.asyncio
    async def test_seed_creates_l2_and_l3_memories(self):
        """Seeder creates both L2 and L3 memories."""
        mock_client = AsyncMock()
        mock_client.create_memory.side_effect = ["mem1", "mem2", "mem3"]

        with patch("evaluation.memory.seeder.MemoryEvaluationClient") as MockClient:
            MockClient.return_value.__aenter__.return_value = mock_client

            seed_content = json.dumps({
                "profiles": {
                    "balanced": {
                        "l2_injected": [
                            {"content": "l2_1", "memory_type": "event"},
                            {"content": "l2_2", "memory_type": "situation"},
                        ],
                        "l3_injected": [
                            {"content": "l3_1", "memory_type": "identity"},
                        ]
                    }
                }
            })

            with patch("builtins.open", mock_open(read_data=seed_content)):
                with patch("evaluation.memory.seeder.Path.exists", return_value=True):
                    seeder = MemorySeeder()
                    result = await seeder.seed("test_user", "test_seed.json", "balanced")

        assert result.success is True
        assert result.user_id == "test_user"
        assert len(result.created_memory_ids) == 3
        assert result.l2_injected_count == 2
        assert result.l3_injected_count == 1

    @pytest.mark.asyncio
    async def test_seed_tracks_created_memory_ids(self):
        """Seeder tracks created memory IDs for cleanup."""
        mock_client = AsyncMock()
        mock_client.create_memory.return_value = "mem1"

        with patch("evaluation.memory.seeder.MemoryEvaluationClient") as MockClient:
            MockClient.return_value.__aenter__.return_value = mock_client

            seed_content = json.dumps({
                "profiles": {
                    "minimal": {
                        "l3_injected": [{"content": "test", "memory_type": "identity"}]
                    }
                }
            })

            with patch("builtins.open", mock_open(read_data=seed_content)):
                with patch("evaluation.memory.seeder.Path.exists", return_value=True):
                    seeder = MemorySeeder()
                    await seeder.seed("test_user", "test_seed.json", "minimal")

        assert len(seeder.created_memory_ids) == 1
        assert "mem1" in seeder.created_memory_ids


class TestCleanupSeedMemories:
    """T-MEM-4: Seeder cleans up created memories."""

    @pytest.mark.asyncio
    async def test_cleanup_deletes_created_memories(self):
        """Cleanup deletes all created memories via batch API."""
        mock_client = AsyncMock()
        mock_client.cleanup_memories.return_value = 3

        with patch("evaluation.memory.seeder.MemoryEvaluationClient") as MockClient:
            MockClient.return_value.__aenter__.return_value = mock_client

            seeder = MemorySeeder()
            seeder._created_memory_ids = ["mem1", "mem2", "mem3"]

            deleted = await seeder.cleanup("test_user")

        assert deleted == 3
        assert len(seeder.created_memory_ids) == 0
        mock_client.cleanup_memories.assert_called_once_with("test_user")

    @pytest.mark.asyncio
    async def test_cleanup_empty_when_no_memories(self):
        """Cleanup does nothing when no memories were created."""
        seeder = MemorySeeder()
        deleted = await seeder.cleanup("test_user")
        assert deleted == 0

    @pytest.mark.asyncio
    async def test_cleanup_handles_deletion_errors(self):
        """Cleanup handles API errors gracefully."""
        mock_client = AsyncMock()
        mock_client.cleanup_memories.side_effect = Exception("API error")

        with patch("evaluation.memory.seeder.MemoryEvaluationClient") as MockClient:
            MockClient.return_value.__aenter__.return_value = mock_client

            seeder = MemorySeeder()
            seeder._created_memory_ids = ["mem1", "mem2", "mem3"]

            deleted = await seeder.cleanup("test_user")

        assert deleted == 0
        assert len(seeder.created_memory_ids) == 0


class TestMemorySeedResult:
    """T-MEM-5: MemorySeedResult models work correctly."""

    def test_result_success(self):
        """Success result has correct fields."""
        result = MemorySeedResult(
            user_id="test_user",
            created_memory_ids=["mem1", "mem2"],
            l1_context=["ctx1"],
            l2_injected_count=1,
            l3_injected_count=1,
            success=True,
        )
        assert result.success is True
        assert result.error_message is None
        assert len(result.created_memory_ids) == 2

    def test_result_failure(self):
        """Failure result has error message."""
        result = MemorySeedResult(
            user_id="test_user",
            success=False,
            error_message="Failed to seed",
        )
        assert result.success is False
        assert result.error_message == "Failed to seed"
        assert len(result.created_memory_ids) == 0
