"""A checkpointer that holds one chat run's writes until the reply is accepted.

The graph saves a checkpoint at every step. A reply that misses the chat deadline must leave no
trace in the thread, so the run writes into this buffer and nothing reaches Postgres. The caller
calls flush() only for a reply that made its deadline. Reads go straight to the real saver: the
graph reads the thread once, when a run starts, and that is before any write of its own.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)


class DeferredCheckpointer(BaseCheckpointSaver):
    def __init__(self, target: BaseCheckpointSaver) -> None:
        super().__init__(serde=target.serde)
        self._target = target
        self._ops: list[tuple[str, tuple[Any, ...]]] = []  # in the order the graph wrote them

    def get_tuple(self, config: dict[str, Any]) -> CheckpointTuple | None:
        return self._target.get_tuple(config)

    def list(
        self,
        config: dict[str, Any] | None,
        *,
        filter: dict[str, Any] | None = None,  # noqa: A002 - the base class's name
        before: dict[str, Any] | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        return self._target.list(config, filter=filter, before=before, limit=limit)

    def put(
        self,
        config: dict[str, Any],
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> dict[str, Any]:
        self._ops.append(("put", (config, checkpoint, metadata, new_versions)))
        configurable = config["configurable"]
        return {
            "configurable": {
                "thread_id": configurable["thread_id"],
                "checkpoint_ns": configurable.get("checkpoint_ns", ""),
                "checkpoint_id": checkpoint["id"],
            }
        }

    def put_writes(
        self,
        config: dict[str, Any],
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        self._ops.append(("put_writes", (config, list(writes), task_id, task_path)))

    def delete_thread(self, thread_id: str) -> None:
        self._target.delete_thread(thread_id)

    def flush(self) -> None:
        """Writes everything buffered, in order. Call only for a reply that made its deadline."""
        for kind, args in self._ops:
            if kind == "put":
                self._target.put(*args)
            else:
                self._target.put_writes(*args)
        self._ops.clear()

