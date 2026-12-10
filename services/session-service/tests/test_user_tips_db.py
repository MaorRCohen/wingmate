"""The user-tips report against the database: which memories it reads, and the demo's seed and
cleanup. Needs TEST_DATABASE_URL (CI runs it with pgvector). Embeddings are fake; nothing calls
Bedrock. Synthetic data only.
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.memory_store import postgres_memory_store
from app.db import User
from app.memories import SOURCE_USER, MemoryService, NewFact
from fakes import FakeEmbeddings
from helpers import NOW

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "user_tips_report.py"

spec = importlib.util.spec_from_file_location("user_tips_report", SCRIPT)
tips_report = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tips_report  # a dataclass looks its module up by name
spec.loader.exec_module(tips_report)

REAL_TIP = "לכתוב כל לילה שלוש שורות על מה שהיה טוב"
SYNTHETIC_TIP = "לסכם את היום בכתב לפני השינה"
CONVERSATION_TEXT = "אני מרגישה לבד בערבים"
OLD_MODEL_TIP = "לצאת להליכה קצרה אחרי הארוחה"
OLD_MODEL = "an-older-embedding-model"


@pytest.fixture
def store(engine, settings):
    with postgres_memory_store(engine, FakeEmbeddings(), settings.embed_model_id) as opened:
        yield opened


@pytest.fixture
def memories(store, clock, settings) -> MemoryService:
    return MemoryService(store, clock, settings)


def add_user(engine, user_id: uuid.UUID, *, synthetic: bool) -> None:
    with Session(engine) as session:
        session.add(
            User(
                id=user_id,
                email=f"{user_id.hex}@synthetic.test",
                password_hash=tips_report.UNUSABLE_HASH,
                birth_year=1995,
                consent_at=NOW,
                terms_version="synthetic",
                is_synthetic=synthetic,
                created_at=NOW,
            )
        )
        session.commit()


def synthetic_user_count(engine) -> int:
    with Session(engine) as session:
        query = select(func.count()).select_from(User).where(User.is_synthetic.is_(True))
        return session.scalar(query)


def tip_texts(engine, settings, *, include_synthetic: bool) -> set[str]:
    tips = tips_report.fetch_tips(
        engine, settings.embed_model_id, include_synthetic=include_synthetic
    )
    return {tip.text for tip in tips}


def test_a_conversation_memory_is_not_read(engine, settings, memories):
    user = uuid.uuid4()
    memories.write_facts(user, [NewFact(kind="fact", text=CONVERSATION_TEXT)])
    assert CONVERSATION_TEXT not in tip_texts(engine, settings, include_synthetic=True)


def test_a_tip_the_user_gave_is_read(engine, settings, memories):
    user = uuid.uuid4()
    memories.write_facts(user, [NewFact(kind="fact", text=REAL_TIP, source=SOURCE_USER)])
    assert tip_texts(engine, settings, include_synthetic=False) == {REAL_TIP}


def test_synthetic_users_are_left_out_of_a_real_run(engine, settings, memories):
    real, synthetic = uuid.uuid4(), uuid.uuid4()
    add_user(engine, synthetic, synthetic=True)
    memories.write_facts(real, [NewFact(kind="fact", text=REAL_TIP, source=SOURCE_USER)])
    memories.write_facts(synthetic, [NewFact(kind="fact", text=SYNTHETIC_TIP, source=SOURCE_USER)])
    assert tip_texts(engine, settings, include_synthetic=False) == {REAL_TIP}


def test_a_demo_run_reads_the_synthetic_users_too(engine, settings, memories):
    real, synthetic = uuid.uuid4(), uuid.uuid4()
    add_user(engine, synthetic, synthetic=True)
    memories.write_facts(real, [NewFact(kind="fact", text=REAL_TIP, source=SOURCE_USER)])
    memories.write_facts(synthetic, [NewFact(kind="fact", text=SYNTHETIC_TIP, source=SOURCE_USER)])
    assert tip_texts(engine, settings, include_synthetic=True) == {REAL_TIP, SYNTHETIC_TIP}


def test_a_tip_embedded_by_another_model_is_left_out(engine, settings, store, memories):
    user = uuid.uuid4()
    memories.write_facts(user, [NewFact(kind="fact", text=REAL_TIP, source=SOURCE_USER)])
    namespace = ("memories", str(user))
    value = {
        "kind": "fact",
        "text": OLD_MODEL_TIP,
        "source": SOURCE_USER,
        "created_at": NOW.isoformat(),
        "updated_at": NOW.isoformat(),
        "embed_model": OLD_MODEL,
    }
    store.put(namespace, uuid.uuid4().hex, value)
    assert tip_texts(engine, settings, include_synthetic=True) == {REAL_TIP}


def test_the_owners_are_counted_per_user(engine, settings, memories):
    first, second = uuid.uuid4(), uuid.uuid4()
    memories.write_facts(first, [NewFact(kind="fact", text=REAL_TIP, source=SOURCE_USER)])
    memories.write_facts(first, [NewFact(kind="fact", text=OLD_MODEL_TIP, source=SOURCE_USER)])
    memories.write_facts(second, [NewFact(kind="fact", text=SYNTHETIC_TIP, source=SOURCE_USER)])
    tips = tips_report.fetch_tips(engine, settings.embed_model_id, include_synthetic=True)
    assert len({tip.owner for tip in tips}) == 2


def test_demo_seed_adds_the_synthetic_users(engine, memories):
    tips_report.seed_demo(engine, memories, NOW)
    assert synthetic_user_count(engine) == len(tips_report.DEMO_NUMBERS)


def test_demo_seed_stores_the_demo_tips_as_user_tips(engine, settings, memories):
    tips_report.seed_demo(engine, memories, NOW)
    expected = {tip_text for _, tip_text in tips_report.DEMO_TIPS}
    assert tip_texts(engine, settings, include_synthetic=True) == expected


def test_demo_cleanup_removes_the_synthetic_users(engine, memories):
    tips_report.seed_demo(engine, memories, NOW)
    tips_report.clean_demo(engine, memories)
    assert synthetic_user_count(engine) == 0


def test_demo_cleanup_removes_the_demo_memories(engine, memories):
    tips_report.seed_demo(engine, memories, NOW)
    tips_report.clean_demo(engine, memories)
    assert memories.list_for(tips_report.demo_user_id(1)) == []
