// What the assistant knows about the user, and the delete with its undo. A delete takes the memory
// off the list at once and asks the server only after UNDO_MS: until then "ביטול" puts it back.
// Leaving the page before the time is up sends the delete at once, so a click is never lost.

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { Memory } from "@/api/types";
import type { Key } from "@/i18n/he";

export const UNDO_MS = 5000;

type Pending = { memory: Memory; index: number; timer: ReturnType<typeof setTimeout> };

function insertAt(list: readonly Memory[], index: number, memory: Memory): Memory[] {
  return [...list.slice(0, index), memory, ...list.slice(index)];
}

export function useMemories() {
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState<Key | null>(null);
  const [items, setItems] = useState<Memory[]>([]);
  const [deleting, setDeleting] = useState<Memory | null>(null);
  const pending = useRef<Pending | null>(null);

  useEffect(() => {
    let active = true;
    api
      .memories()
      .then((list) => {
        if (active) setItems(list);
      })
      .catch((error: unknown) => {
        if (active) setFailed(errorKey(error, "other"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  /** Asks the server to delete. A refusal puts the memory back where it was. */
  const commit = useCallback(async (memory: Memory, index: number) => {
    try {
      await api.deleteMemory(memory.key);
    } catch (error: unknown) {
      setItems((list) => insertAt(list, index, memory));
      setFailed(errorKey(error, "other"));
    }
  }, []);

  /** Sends the pending delete now, if there is one. */
  const flush = useCallback(() => {
    const current = pending.current;
    if (current === null) return;
    clearTimeout(current.timer);
    pending.current = null;
    setDeleting(null);
    void commit(current.memory, current.index);
  }, [commit]);

  // Leaving the page sends a pending delete at once (see the note above).
  useEffect(() => () => flush(), [flush]);

  function remove(memory: Memory) {
    flush();
    const index = items.findIndex((item) => item.key === memory.key);
    if (index < 0) return;
    setItems((list) => list.filter((item) => item.key !== memory.key));
    const timer = setTimeout(flush, UNDO_MS);
    pending.current = { memory, index, timer };
    setDeleting(memory);
  }

  function undo() {
    const current = pending.current;
    if (current === null) return;
    clearTimeout(current.timer);
    pending.current = null;
    setDeleting(null);
    setItems((list) => insertAt(list, current.index, current.memory));
  }

  function replace(updated: Memory) {
    setItems((list) => list.map((item) => (item.key === updated.key ? updated : item)));
  }

  return { loading, failed, setFailed, items, deleting, remove, undo, replace };
}
