"""The deferred checkpointer: a run's writes reach the real saver only when flush() is called."""

from langgraph.checkpoint.memory import InMemorySaver

from app.agent.deferred import DeferredCheckpointer

CONFIG = {"configurable": {"thread_id": "synthetic-thread-noa", "checkpoint_ns": ""}}


def checkpoint(checkpoint_id: str) -> dict:
    return {
        "v": 1,
        "id": checkpoint_id,
        "ts": "2026-12-05T10:00:00+00:00",
        "channel_values": {},
        "channel_versions": {},
        "versions_seen": {},
        "updated_channels": None,
    }


def stored_ids(saver: InMemorySaver) -> list[str]:
    return [tuple_.checkpoint["id"] for tuple_ in saver.list(CONFIG)]


def test_nothing_reaches_the_real_saver_before_flush():
    target = InMemorySaver()
    deferred = DeferredCheckpointer(target)

    deferred.put(CONFIG, checkpoint("c1"), {}, {})
    deferred.put_writes(CONFIG, [("messages", "synthetic")], task_id="t1")

    assert stored_ids(target) == []
    assert target.get_tuple(CONFIG) is None


def test_flush_writes_everything_in_order_and_returns_the_new_config():
    target = InMemorySaver()
    deferred = DeferredCheckpointer(target)

    returned = deferred.put(CONFIG, checkpoint("c1"), {}, {})
    deferred.put(returned, checkpoint("c2"), {}, {})
    deferred.flush()

    assert returned["configurable"]["checkpoint_id"] == "c1"
    assert stored_ids(target) == ["c2", "c1"]  # newest first, as the saver lists them


def test_a_buffer_that_is_never_flushed_writes_nothing():
    target = InMemorySaver()
    deferred = DeferredCheckpointer(target)
    deferred.put(CONFIG, checkpoint("c1"), {}, {})

    # The run was abandoned: nobody calls flush(), so the buffer is simply dropped with it.

    assert stored_ids(target) == []
