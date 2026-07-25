"""
Shared fixtures for Memory system tests (Sprint 5.1).

Provides:
  - mock_memories: 15-20 Mock Core Memories covering all 9 types
  - Mock LLM provider for extraction/summarization
  - In-memory SQLite DB setup for memory tests
"""

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from db.base import Base
from engine.memory.agent import MemoryManagerAgent
from engine.memory.models import MemoryResult
from engine.provider.base import LLMProvider


# ── Mock LLM Provider for extraction tests ─────────────────────

class _MockExtractionProvider(LLMProvider):
    """Returns predefined extraction responses for testing.

    Does NOT call any external API — returns canned JSON.
    """

    def __init__(self, responses: list[str] | None = None):
        self._responses = responses or []
        self._call_count = 0
        self.calls: list[dict] = []  # Record all generate() calls

    async def generate(
        self, messages: list[dict], *, max_tokens=1024, temperature=0.7, stop=None,
    ) -> str:
        self.calls.append({"messages": messages, "max_tokens": max_tokens})
        if self._call_count < len(self._responses):
            resp = self._responses[self._call_count]
            self._call_count += 1
            return resp
        self._call_count += 1
        return "[]"


class _EchoProvider(LLMProvider):
    """Returns user input as output — for MockProvider compatibility."""

    async def generate(
        self, messages: list[dict], *, max_tokens=1024, temperature=0.7, stop=None,
    ) -> str:
        # Return last user message content
        for m in reversed(messages):
            if m.get("role") == "user":
                return m.get("content", "")
        return ""


# ── Mock Core Memory Set (§7.4, Appendix B) ────────────────────

def build_mock_memories(
    base_time: datetime | None = None,
) -> list[MemoryResult]:
    """Build 18 Mock Core Memories for a fictional user 'Xiao Ming'.

    Covers all 9 memory types across simulated sessions spanning
    ~3 weeks. Used for retrieval and continuity tests.

    User profile: Xiao Ming, 24, computer science graduate,
    experiencing career anxiety and parental pressure.
    """
    t = base_time or datetime(2026, 7, 19, tzinfo=timezone.utc)

    def _d(days_ago: int) -> datetime:
        return t - timedelta(days=days_ago)

    return [
        # ── Identity (3) ──────────────────────────────────
        MemoryResult(
            id="mem-001", memory_type="identity", memory_tier="core",
            content="用户认为自己是一个感性大于理性的人，做决定时更依赖直觉和情感",
            importance=0.8, confidence=0.85, status="active",
            source_session_ids=["sess-001"], created_at=_d(20), updated_at=_d(20),
        ),
        MemoryResult(
            id="mem-002", memory_type="identity", memory_tier="core",
            content="用户说'帮助别人让我觉得有意义'，对服务型工作有认同感",
            importance=0.7, confidence=0.75, status="active",
            source_session_ids=["sess-002"], created_at=_d(15), updated_at=_d(15),
        ),
        MemoryResult(
            id="mem-003", memory_type="identity", memory_tier="core",
            content="用户认为自己'不擅长在大场合说话'，'一到面试就紧张'",
            importance=0.65, confidence=0.7, status="active",
            source_session_ids=["sess-001", "sess-003"], created_at=_d(14), updated_at=_d(5),
        ),

        # ── Value (2) ──────────────────────────────────────
        MemoryResult(
            id="mem-004", memory_type="value", memory_tier="core",
            content="用户多次提到'不想为了钱做不认可的事'，价值观中'诚实'和'意义'权重很高",
            importance=0.75, confidence=0.8, status="active",
            source_session_ids=["sess-001", "sess-003"], created_at=_d(18), updated_at=_d(8),
        ),
        MemoryResult(
            id="mem-005", memory_type="value", memory_tier="core",
            content="用户把'独立'视为重要的个人品质，不愿依赖父母的决定",
            importance=0.7, confidence=0.75, status="active",
            source_session_ids=["sess-002"], created_at=_d(14), updated_at=_d(14),
        ),

        # ── Situation (2) ──────────────────────────────────
        MemoryResult(
            id="mem-006", memory_type="situation", memory_tier="core",
            content="用户即将从计算机专业毕业，正在求职中，已投递约20份简历",
            importance=0.6, confidence=0.9, status="active",
            source_session_ids=["sess-001"], created_at=_d(20), updated_at=_d(20),
        ),
        MemoryResult(
            id="mem-007", memory_type="situation", memory_tier="core",
            content="用户最近三周参加了5次面试，拿到1个offer但不确定是否接受",
            importance=0.55, confidence=0.85, status="active",
            source_session_ids=["sess-003", "sess-004"], created_at=_d(3), updated_at=_d(3),
        ),

        # ── Concern (2) ────────────────────────────────────
        MemoryResult(
            id="mem-008", memory_type="concern", memory_tier="core",
            content="用户持续担心让父母失望，尤其父亲对职业选择有很强期待",
            importance=0.85, confidence=0.9, status="active",
            source_session_ids=["sess-001", "sess-002", "sess-003"],
            created_at=_d(20), updated_at=_d(6),
        ),
        MemoryResult(
            id="mem-009", memory_type="concern", memory_tier="core",
            content="用户担心自己'不够聪明'，尽管客观上成绩不错（GPA 3.7）",
            importance=0.7, confidence=0.75, status="active",
            source_session_ids=["sess-002"], created_at=_d(14), updated_at=_d(14),
        ),

        # ── Goal (2) ───────────────────────────────────────
        MemoryResult(
            id="mem-010", memory_type="goal", memory_tier="core",
            content="用户想找到一份'不只是赚钱、能创造价值'的工作",
            importance=0.8, confidence=0.8, status="active",
            source_session_ids=["sess-001", "sess-004"], created_at=_d(18), updated_at=_d(2),
        ),
        MemoryResult(
            id="mem-011", memory_type="goal", memory_tier="core",
            content="用户打算在三个月内尝试三个不同方向：互联网产品、教育科技、非营利组织",
            importance=0.6, confidence=0.75, status="active",
            source_session_ids=["sess-004"], created_at=_d(1), updated_at=_d(1),
        ),

        # ── Event (2) ──────────────────────────────────────
        MemoryResult(
            id="mem-012", memory_type="event", memory_tier="core",
            content="用户高中时因为老师当众否定他的作文，开始长期自我怀疑",
            importance=0.75, confidence=0.8, status="active",
            source_session_ids=["sess-002"], created_at=_d(15), updated_at=_d(15),
        ),
        MemoryResult(
            id="mem-013", memory_type="event", memory_tier="core",
            content="用户在大二实习中发现'解决实际问题比考高分更有成就感'",
            importance=0.6, confidence=0.75, status="active",
            source_session_ids=["sess-001"], created_at=_d(20), updated_at=_d(20),
        ),

        # ── Relationship (2) ───────────────────────────────
        MemoryResult(
            id="mem-014", memory_type="relationship", memory_tier="core",
            content="用户提到父亲对他的职业期望很高，这让他感到持续的压力",
            importance=0.8, confidence=0.9, status="active",
            source_session_ids=["sess-001", "sess-003", "sess-004"],
            created_at=_d(20), updated_at=_d(3),
        ),
        MemoryResult(
            id="mem-015", memory_type="relationship", memory_tier="core",
            content="用户说女朋友是他'唯一能说真话的人'，'她总是能理解我'",
            importance=0.65, confidence=0.8, status="active",
            source_session_ids=["sess-003"], created_at=_d(8), updated_at=_d(8),
        ),

        # ── Pattern (2) ────────────────────────────────────
        MemoryResult(
            id="mem-016", memory_type="pattern", memory_tier="core",
            content="用户在面对权威评价时（教授、父亲、面试官），反复出现'先自我否定'的反应模式",
            importance=0.85, confidence=0.75, status="active",
            source_session_ids=["sess-001", "sess-002", "sess-003", "sess-004"],
            created_at=_d(12), updated_at=_d(3),
        ),
        MemoryResult(
            id="mem-017", memory_type="pattern", memory_tier="core",
            content="用户注意到自己在压力大时'先切断社交联系'，然后'感到更孤独'",
            importance=0.7, confidence=0.7, status="active",
            source_session_ids=["sess-002", "sess-004"], created_at=_d(10), updated_at=_d(2),
        ),

        # ── Growth (1) ─────────────────────────────────────
        MemoryResult(
            id="mem-018", memory_type="growth", memory_tier="core",
            content="用户对'失败'的定义在变化：三个月前是'没达到别人的期望'，现在开始认为是'发现什么不适合我'",
            importance=0.8, confidence=0.7, status="active",
            source_session_ids=["sess-001", "sess-004"], created_at=_d(1), updated_at=_d(1),
        ),
    ]


# ── Contiguity Test Sessions (3 sessions, ~3 weeks span) ──────

# Session 1 (Week 1): User first expresses career anxiety
SESSION_1_MESSAGES = [
    {"role": "user", "content": "我最近一直在想毕业之后的事情，感觉好迷茫。"},
    {"role": "assistant", "content": "毕业确实是一个重要的转折点。你愿意多说说你在迷茫什么吗？"},
    {"role": "user", "content": "我爸希望我去大厂，说稳定、有面子。但我去面试了几家，感觉那种氛围不适合我。"},
    {"role": "assistant", "content": "你提到'不适合'——能具体说说是什么让你有这种感觉吗？"},
    {"role": "user", "content": "就是大家都在讲技术、讲绩效，没人关心做这件事的意义。我害怕变成一个'只为了钱工作的人'。"},
    {"role": "assistant", "content": "听起来'意义'对你来说很重要。你能回忆起什么时候你感觉自己在做有意义的事吗？"},
    {"role": "user", "content": "大二实习的时候，我帮一个小团队优化了他们的工作流程。老板说'你真的很用心'。那种被需要的感觉很不一样。"},
]

# Session 2 (Week 2): User shares a specific experience
SESSION_2_MESSAGES = [
    {"role": "user", "content": "我今天又去面试了。面试官问我'你最大的弱点是什么'，我突然不知道怎么说。"},
    {"role": "assistant", "content": "那个问题让你卡住了。你当时心里想的是什么？"},
    {"role": "user", "content": "我第一反应就是'我好像什么都做不好'。但其实我GPA不低，项目也做了不少。"},
    {"role": "assistant", "content": "你说的这个第一反应——'什么都做不好'——你觉得它是从哪里来的？"},
    {"role": "user", "content": "不知道……可能就是习惯了吧。高中时候有个老师当着全班说我的作文'毫无价值'，从那之后我每次要展示自己就会紧张。"},
    {"role": "assistant", "content": "那个老师的评价对你影响很深。你有没有注意到，在面对其他权威的时候，你也会有类似的感觉？"},
    {"role": "user", "content": "你这么一说……确实。上次我导师给我反馈，我第一个想法也是'我搞砸了'，但其实他只是提了两个小建议。"},
]

# Session 3 (Week 3, most recent): User is making progress but still struggling
SESSION_3_MESSAGES = [
    {"role": "user", "content": "我拿到一个offer了。一家做教育科技的公司。但我还在犹豫。"},
    {"role": "assistant", "content": "恭喜你拿到offer！你犹豫的原因是什么？"},
    {"role": "user", "content": "薪资比大厂低一截。我爸听说之后第一句话就是'再找找吧，这个不够好'。"},
    {"role": "assistant", "content": "你父亲的反应让你怎么想？"},
    {"role": "user", "content": "我又开始怀疑自己了。但昨天我女朋友说：'你自己觉得这个工作怎么样？'我想了想，其实我挺心动的。教育科技，帮助别人学习，听起来就很有意义。"},
    {"role": "assistant", "content": "你用了'心动'这个词。听起来你和三周前比起来，对自己的方向更清晰了一些。"},
    {"role": "user", "content": "对。我以前觉得'失败就是没达到别人期望'，现在好像慢慢觉得……'失败是发现什么不适合我'。这个offer就算最后不去，至少我知道教育方向是我感兴趣的。"},
]


# ── DB fixture ────────────────────────────────────────────────

@pytest_asyncio.fixture
async def memory_db():
    """In-memory SQLite engine for memory tests.

    Creates all tables, yields an async session factory, then drops everything.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    yield factory

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


# ── Agent fixtures ────────────────────────────────────────────

@pytest.fixture
def memory_agent():
    """Fresh MemoryManagerAgent with default sub-components."""
    return MemoryManagerAgent()


@pytest.fixture
def mock_memories_fixture():
    """18 mock core memories for retrieval testing."""
    return build_mock_memories()


@pytest.fixture
def mock_extraction_provider():
    """Provider that returns valid L1/L2/L3 extraction JSON."""
    return _MockExtractionProvider(responses=[
        # L1 context extraction
        '["用户在担心毕业后的方向", "用户的父亲希望他去大厂工作", "用户觉得大厂面试氛围不适合自己", "用户害怕变成只为了钱工作的人"]',
        # L2 temporary extraction
        '[{"content": "用户正在参加多轮面试，对教育科技方向产生了兴趣", "memory_type": "situation", "importance": 0.7, "confidence": 0.8, "source_text": "我拿到一个offer了", "reason": "用户的求职状态正在发生变化", "proposed_tier": "temporary"}, {"content": "用户对父母期望的压力仍然存在，但开始尝试独立判断", "memory_type": "concern", "importance": 0.75, "confidence": 0.8, "source_text": "我爸听说之后第一句话就是再找找吧", "reason": "跨会话反复出现，重要性高", "proposed_tier": "temporary"}]',
        # L3 candidate extraction
        '[{"content": "用户对失败的认知发生了转变：从害怕达不到别人期望转变为发现什么不适合自己", "memory_type": "growth", "importance": 0.85, "confidence": 0.7, "source_text": "我以前觉得失败就是没达到别人期望，现在好像慢慢觉得失败是发现什么不适合我", "reason": "这是一个重要的认知转变，具有长期价值", "proposed_tier": "core"}]',
        # Session summary
        '{"summary_text": "用户本次主要讨论了求职进展：拿到教育科技公司offer但犹豫是否接受，因为薪资不如大厂且父亲不满意。用户开始反思自己对失败的认知变化。", "key_topics": ["求职进展", "父亲期望", "自我认知变化"], "emotional_arc": "开始焦虑 → 中间犹豫 → 末尾有成长感", "decisions_mentioned": [], "unresolved_questions": ["是否接受教育科技公司的offer"], "continuity_hooks": ["用户对失败的认知在变化", "教育科技方向可能是用户真正感兴趣的领域"]}',
    ])


# ── Service layer fixtures for integration tests ────────────────

@pytest.fixture(scope="session")
def _in_memory_engine():
    """Shared in-memory SQLite engine."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    yield engine
    engine.sync_engine.dispose()


@pytest.fixture(scope="session")
async def _create_tables(_in_memory_engine):
    """Create all tables once per session."""
    async with _in_memory_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with _in_memory_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def session_factory(_in_memory_engine, _create_tables):
    """Session factory for integration tests."""
    yield async_sessionmaker(_in_memory_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def memory_service_with_mocked_session(session_factory):
    """MemoryService with mocked session factory."""
    from unittest.mock import patch
    with patch('services.memory_service.async_session_factory', session_factory):
        from services.memory_service import memory_service
        yield memory_service


@pytest.fixture
async def test_user(session_factory):
    """Create a test user."""
    import uuid
    from sqlalchemy import text
    from db.models.user import User
    user_id = str(uuid.uuid4())
    async with session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        user = User(id=user_id)
        session.add(user)
        await session.commit()
    return user_id


@pytest.fixture
async def test_session(session_factory, test_user):
    """Create a test session."""
    import uuid
    from sqlalchemy import text
    from db.models.session import Session
    session_id = str(uuid.uuid4())
    async with session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        session_obj = Session(id=session_id, user_id=test_user)
        session.add(session_obj)
        await session.commit()
    return session_id
