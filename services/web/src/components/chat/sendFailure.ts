// What the chat does when a message could not be sent. The message is never kept on the server in
// these cases, so the screen puts the text back into the box and decides what to show.

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { ACCOUNT_DELETING, errorKey, IN_CRISIS, MODEL_BUSY } from "@/api/errors";
import type { Key } from "@/i18n/he";

export type FailureOutcome =
  | { kind: "notice"; key: Key } // a line under the composer
  | { kind: "weekEnd" } // the week's minutes are used up
  | { kind: "stop" } // a check-in is due: the stop screen
  | { kind: "ended" }; // the part is no longer active: back to the start

/**
 * The outcome for an error from POST /chat. Only the crisis code opens the stop screen; a busy model
 * or a deleting account keeps the text in the box and says so.
 */
export async function failureOutcome(error: unknown): Promise<FailureOutcome> {
  if (error instanceof ApiError && error.code === MODEL_BUSY) {
    return { kind: "notice", key: "chatModelBusy" };
  }
  if (error instanceof ApiError && error.status === 503) {
    return { kind: "notice", key: "chatTooSlow" };
  }
  if (error instanceof ApiError && error.code === IN_CRISIS) {
    return { kind: "stop" };
  }
  if (error instanceof ApiError && error.status === 409 && error.code !== ACCOUNT_DELETING) {
    return conflictOutcome();
  }
  return { kind: "notice", key: errorKey(error, "other") };
}

/**
 * A 409 that is not the crisis: the week is used up, or the part is no longer active. The budget
 * tells them apart, so the server's message text is never read.
 */
async function conflictOutcome(): Promise<FailureOutcome> {
  try {
    const budget = await api.budget();
    if (budget.week_closed) return { kind: "weekEnd" };
    return { kind: "ended" };
  } catch {
    return { kind: "notice", key: "errorGeneric" };
  }
}
