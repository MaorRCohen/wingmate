"""Migrations: the schema comes only from Alembic. The migrate script is safe on every deploy.

These run against the real Postgres at TEST_DATABASE_URL. The engine fixture starts each test from
a schema built by `migrate`. The "server" tests rebuild main's schema with the frozen models in
legacy_models.py, which is what the EC2 database holds today (create_all, no version table).
"""

from __future__ import annotations

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

import legacy_models as legacy
from app.db import SCHEMA, Base, include_in_autogenerate, utc_now
from app.embeddings import EMBEDDING_DIM
from app.migrate import ALEMBIC_INI, BASELINE, UnknownSchemaState, main, migrate

HEAD = "002_research_cards"
SYNTHETIC_USER = "noa-test"  # the persona used in tests; never real data
SAVED_ANSWER = "Synthetic answer from Noa."


def alembic_config(engine: Engine) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["engine"] = engine
    return config


def scalars(engine: Engine, sql: str) -> list:
    with engine.connect() as connection:
        return list(connection.execute(text(sql)).scalars())


def scalar(engine: Engine, sql: str):
    return scalars(engine, sql)[0]


def revisions(engine: Engine) -> list[str]:
    return scalars(engine, f"SELECT version_num FROM {SCHEMA}.alembic_version")


def differences(engine: Engine, metadata) -> list:
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_schemas": True,
                "include_name": include_in_autogenerate,
                "version_table_schema": SCHEMA,
            },
        )
        return compare_metadata(context, metadata)


def drop_schema(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))


def build_main_schema(engine: Engine) -> None:
    """The schema main's create_all made on the server: no version table, no card columns."""
    drop_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    legacy.Base.metadata.create_all(engine)


def seed_main_data(engine: Engine) -> int:
    """Three placeholder docs as main seeded them, and one saved answer whose findings point at two.

    Returns the answer id.
    """
    vector = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
    with Session(engine) as session:
        question = legacy.Question(
            order=1, text="Synthetic question?", depth="short", is_required=True
        )
        session.add(question)
        session.flush()
        docs = [
            legacy.ResearchDoc(
                title=f"Synthetic placeholder {number}",
                publisher="placeholder - not real research",
                url=None,
                evidence_level="placeholder",
                topic="synthetic",
                chunk_text="Synthetic placeholder text.",
                embedding=vector,
            )
            for number in (1, 2, 3)
        ]
        session.add_all(docs)
        session.flush()
        answer = legacy.Answer(
            user_id=SYNTHETIC_USER,
            question_id=question.id,
            text=SAVED_ANSWER,
            answered_at=utc_now(),
        )
        session.add(answer)
        session.flush()
        session.add_all(
            legacy.AnswerFinding(
                answer_id=answer.id, research_doc_id=doc.id, finding=doc.chunk_text
            )
            for doc in docs[:2]
        )
        session.commit()
        return answer.id


def placeholder_docs(engine: Engine) -> int:
    return scalar(
        engine,
        f"SELECT count(*) FROM {SCHEMA}.research_doc WHERE evidence_level = 'placeholder'",
    )


def findings_of(engine: Engine, answer_id: int) -> int:
    return scalar(
        engine,
        f"SELECT count(*) FROM {SCHEMA}.answer_finding WHERE answer_id = {answer_id}",
    )


def saved_answer_text(engine: Engine, answer_id: int) -> str:
    return scalar(engine, f"SELECT text FROM {SCHEMA}.answer WHERE id = {answer_id}")


def test_a_fresh_database_is_at_head_and_matches_the_models(engine: Engine):
    assert revisions(engine) == [HEAD]
    assert differences(engine, Base.metadata) == []


def test_the_baseline_is_exactly_main_schema(engine: Engine):
    command.downgrade(alembic_config(engine), BASELINE)

    assert revisions(engine) == [BASELINE]
    assert differences(engine, legacy.Base.metadata) == []


def test_running_the_migrate_script_twice_changes_nothing(engine: Engine):
    migrate(engine)
    migrate(engine)

    assert revisions(engine) == [HEAD]  # one version row, not one per run
    assert differences(engine, Base.metadata) == []


def test_the_migrate_script_exits_0_when_current_and_1_when_a_migration_fails(
    engine: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch, capsys
):
    monkeypatch.setenv("DATABASE_URL", database_url)
    assert main() == 0

    build_main_schema(engine)
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {SCHEMA}.research_doc ADD COLUMN card_id integer"))

    assert main() == 1
    assert "rolled back" in capsys.readouterr().err


def test_an_existing_server_schema_is_stamped_and_keeps_its_saved_answers(engine: Engine):
    build_main_schema(engine)
    answer_id = seed_main_data(engine)
    assert placeholder_docs(engine) == 3

    migrate(engine)

    assert revisions(engine) == [HEAD]
    assert saved_answer_text(engine, answer_id) == SAVED_ANSWER
    assert findings_of(engine, answer_id) == 0  # the findings went with the placeholder docs
    assert placeholder_docs(engine) == 0
    assert differences(engine, Base.metadata) == []


def test_a_failing_migration_changes_nothing_and_leaves_the_schema_at_the_baseline(engine: Engine):
    build_main_schema(engine)
    answer_id = seed_main_data(engine)
    # 002 deletes the placeholders first, then adds card_id. A column that already exists makes
    # its add_column fail, so the deletes must be rolled back too.
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {SCHEMA}.research_doc ADD COLUMN card_id integer"))

    with pytest.raises(ProgrammingError):
        migrate(engine)

    assert revisions(engine) == [BASELINE]
    assert placeholder_docs(engine) == 3
    assert findings_of(engine, answer_id) == 2
    assert saved_answer_text(engine, answer_id) == SAVED_ANSWER


def test_downgrade_to_the_baseline_then_upgrade_again(engine: Engine):
    command.downgrade(alembic_config(engine), BASELINE)

    migrate(engine)

    assert revisions(engine) == [HEAD]
    assert differences(engine, Base.metadata) == []


def test_a_schema_with_some_of_main_tables_and_no_version_table_is_not_guessed_at(engine: Engine):
    drop_schema(engine)
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        connection.execute(text(f"CREATE TABLE {SCHEMA}.question (id integer)"))

    with pytest.raises(UnknownSchemaState):
        migrate(engine)

    assert "alembic_version" not in inspect(engine).get_table_names(schema=SCHEMA)
