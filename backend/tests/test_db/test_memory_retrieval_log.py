import uuid

import pytest
from sqlalchemy import select

from db.models.memory_retrieval_log import MemoryRetrievalLog
from db.models.user import User


@pytest.mark.asyncio
async def test_create_retrieval_log(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    log_id = str(uuid.uuid4())
    retrieval_log = MemoryRetrievalLog(
        id=log_id,
        session_id="session-1",
        user_id=user_id,
        message_id="msg-1",
        query_text="工作压力",
        l3_retrieved_all=[
            {"memory_id": "mem-1", "content": "用户重视工作生活平衡", "memory_type": "value",
             "memory_tier": "core", "importance": 0.8, "match_score": 0.95, "match_reasons": ["工作压力"]},
            {"memory_id": "mem-2", "content": "用户有焦虑倾向", "memory_type": "concern",
             "memory_tier": "core", "importance": 0.7, "match_score": 0.88, "match_reasons": ["压力"]},
        ],
        l2_retrieved_all=[
            {"memory_id": "temp-1", "content": "最近项目截止日期", "memory_type": "situation",
             "memory_tier": "temporary", "importance": 0.9, "match_score": 0.92, "match_reasons": ["工作"]},
        ],
        l3_injected=[
            {"memory_id": "mem-1", "content": "用户重视工作生活平衡", "memory_type": "value",
             "memory_tier": "core", "importance": 0.8, "match_score": 0.95, "match_reasons": ["工作压力"]},
        ],
        l2_injected=[
            {"memory_id": "temp-1", "content": "最近项目截止日期", "memory_type": "situation",
             "memory_tier": "temporary", "importance": 0.9, "match_score": 0.92, "match_reasons": ["工作"]},
        ],
        l1_context=["用户刚结束会议", "用户提到deadline"],
        total_tokens_used=150,
        retrieval_stage="EXPRESSION",
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == log_id))
    found_log = result.scalar_one()
    assert found_log.id == log_id
    assert found_log.user_id == user_id
    assert found_log.session_id == "session-1"
    assert found_log.query_text == "工作压力"
    assert len(found_log.l3_retrieved_all) == 2
    assert len(found_log.l2_retrieved_all) == 1
    assert len(found_log.l3_injected) == 1
    assert len(found_log.l2_injected) == 1
    assert len(found_log.l1_context) == 2
    assert found_log.total_tokens_used == 150
    assert found_log.retrieval_stage == "EXPRESSION"


@pytest.mark.asyncio
async def test_retrieval_log_minimal(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    retrieval_log = MemoryRetrievalLog(
        id=str(uuid.uuid4()),
        session_id="session-1",
        user_id=user_id,
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == retrieval_log.id))
    found_log = result.scalar_one()
    assert found_log.l3_retrieved_all == []
    assert found_log.l2_retrieved_all == []
    assert found_log.l3_injected == []
    assert found_log.l2_injected == []
    assert found_log.l1_context == []
    assert found_log.total_tokens_used is None
    assert found_log.retrieval_stage is None
    assert found_log.query_text is None
    assert found_log.message_id is None


@pytest.mark.asyncio
async def test_retrieval_log_without_message(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    retrieval_log = MemoryRetrievalLog(
        id=str(uuid.uuid4()),
        session_id="session-1",
        user_id=user_id,
        query_text="test query",
        l3_retrieved_all=[
            {"memory_id": "mem-1", "content": "test", "memory_type": "identity",
             "memory_tier": "core", "importance": 0.5, "match_score": 0.8, "match_reasons": ["test"]},
        ],
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == retrieval_log.id))
    found_log = result.scalar_one()
    assert found_log.message_id is None
    assert found_log.session_id == "session-1"
    assert len(found_log.l3_retrieved_all) == 1


@pytest.mark.asyncio
async def test_retrieval_log_budget_trimming(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    retrieval_log = MemoryRetrievalLog(
        id=str(uuid.uuid4()),
        session_id="session-1",
        user_id=user_id,
        query_text="关于项目的问题",
        l3_retrieved_all=[
            {"memory_id": "mem-1", "content": "项目A相关", "memory_type": "event",
             "memory_tier": "core", "importance": 0.8, "match_score": 0.9, "match_reasons": ["项目"]},
            {"memory_id": "mem-2", "content": "项目B相关", "memory_type": "event",
             "memory_tier": "core", "importance": 0.7, "match_score": 0.75, "match_reasons": ["项目"]},
            {"memory_id": "mem-3", "content": "项目C相关", "memory_type": "event",
             "memory_tier": "core", "importance": 0.6, "match_score": 0.6, "match_reasons": ["项目"]},
        ],
        l2_retrieved_all=[],
        l3_injected=[
            {"memory_id": "mem-1", "content": "项目A相关", "memory_type": "event",
             "memory_tier": "core", "importance": 0.8, "match_score": 0.9, "match_reasons": ["项目"]},
            {"memory_id": "mem-2", "content": "项目B相关", "memory_type": "event",
             "memory_tier": "core", "importance": 0.7, "match_score": 0.75, "match_reasons": ["项目"]},
        ],
        l2_injected=[],
        l1_context=["用户在会议中"],
        total_tokens_used=200,
        retrieval_stage="UNDERSTANDING",
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == retrieval_log.id))
    found_log = result.scalar_one()
    assert len(found_log.l3_retrieved_all) == 3
    assert len(found_log.l3_injected) == 2


@pytest.mark.asyncio
async def test_retrieval_log_l1_context_only(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    retrieval_log = MemoryRetrievalLog(
        id=str(uuid.uuid4()),
        session_id="session-1",
        user_id=user_id,
        l1_context=["用户正在吃饭", "用户提到周末计划"],
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == retrieval_log.id))
    found_log = result.scalar_one()
    assert found_log.l1_context == ["用户正在吃饭", "用户提到周末计划"]
    assert found_log.l3_retrieved_all == []
    assert found_log.l2_retrieved_all == []
    assert found_log.l3_injected == []
    assert found_log.l2_injected == []


@pytest.mark.asyncio
async def test_retrieval_log_query_text(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    retrieval_log = MemoryRetrievalLog(
        id=str(uuid.uuid4()),
        session_id="session-1",
        user_id=user_id,
        query_text="正常长度的查询文本",
    )
    db_session.add(retrieval_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryRetrievalLog).where(MemoryRetrievalLog.id == retrieval_log.id))
    found_log = result.scalar_one()
    assert found_log.query_text == "正常长度的查询文本"


@pytest.mark.asyncio
async def test_retrieval_log_all_stages(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    stages = ["ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH"]
    for stage in stages:
        retrieval_log = MemoryRetrievalLog(
            id=str(uuid.uuid4()),
            session_id=f"session-{stage}",
            user_id=user_id,
            retrieval_stage=stage,
        )
        db_session.add(retrieval_log)
    await db_session.commit()

    for stage in stages:
        result = await db_session.execute(
            select(MemoryRetrievalLog).where(
                MemoryRetrievalLog.session_id == f"session-{stage}"
            )
        )
        found_log = result.scalar_one()
        assert found_log.retrieval_stage == stage