// The weeks whose conversations were deleted during this visit to the app. The journey shows such a
// week as deleted (its summary is gone, and so is its conversation). After a reload the server's own
// data takes over: a week with no summary and no conversation.

import { useSyncExternalStore } from "react";

let deleted: ReadonlySet<string> = new Set();
const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function publish(next: ReadonlySet<string>) {
  deleted = next;
  for (const listener of listeners) listener();
}

/** Remembers that this week's conversation was deleted. Called once the server has deleted it. */
export function markWeekDeleted(weekId: string): void {
  publish(new Set([...deleted, weekId]));
}

/** The ids of the weeks deleted during this visit. Changes when a week is marked. */
export function useDeletedWeeks(): ReadonlySet<string> {
  return useSyncExternalStore(subscribe, () => deleted);
}

/** Forgets every deleted week. For tests only. */
export function resetDeletedWeeks(): void {
  publish(new Set());
}
