// What the chat does when a message could not be sent. The message is never kept on the server in
// these cases, so the screen puts the text back into the box and decides what to show.

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { errorKey } from "@/api/errors";
import type { Key } from "@/i18n/he";

export type FailureOutcome =
  | { kind: "notice"; key: Key } // a line under the composer
  | { kind: "weekEnd" } // the week's minutes are used up
  | { kind: "stop" } // a check-in is due: the stop screen
  | { kind: "ended" }; // the part is no longer active: back to the start

/** The outcome for an error from POST /chat. */
export async function failureOutcome(error: unknown, partId: string): Promise<FailureOutcome> {
  if (error instanceof ApiError && error.status === 503) {
    return { kind: "notice", key: "chatTooSlow" };
  }
  if (error instanceof ApiError && error.status === 409) {
    return conflictOutcome(partId);
  }
  return { kind: "notice", key: errorKey(error, "other") };
}

/**
 * 409 is three things: the week is used up, the part is in crisis (a check-in is due), or the part
 * is no longer active. The budget tells them apart, so the server's message text is never read.
 */
async function conflictOutcome(partId: string): Promise<FailureOutcome> {
  try {
    const budget = await api.budget();
    if (budget.week_closed) return { kind: "weekEnd" };
    if (budget.active_part_id === partId) return { kind: "stop" };
    return { kind: "ended" };
  } catch {
    return { kind: "notice", key: "errorGeneric" };
  }
}
