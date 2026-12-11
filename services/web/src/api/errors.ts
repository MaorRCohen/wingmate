// Turns a failed request into one Hebrew sentence. The choice is made by what the user was doing
// (the action) and the HTTP status, because one status means different things in different actions:
// 409 is "email taken" at signup. "The account is being deleted" has its own code, so it is read from
// that code and never from a bare 409. The server's message text is never read, so a change of
// wording on the server cannot change what the user sees.

import type { Key } from "../i18n/he";
import { ApiError, NETWORK_ERROR } from "./client";

/** The codes the server sends for the failures the app acts on (see services/session-service). */
export const ACCOUNT_DELETING = "account_deleting"; // a write while the account is being deleted (409)
export const IN_CRISIS = "in_crisis"; // the part is in crisis: only a check-in clears it (409)
export const MODEL_BUSY = "model_busy"; // the model failed on every try (503)

/** What the user was doing when the request failed. */
export type FailedAction = "login" | "signup" | "deleteAccount" | "saveSettings" | "other";

/** The dictionary key of the sentence to show for a failed request. */
export function errorKey(error: unknown, action: FailedAction): Key {
  if (!(error instanceof ApiError)) return "errorGeneric";
  if (error.code === NETWORK_ERROR) return "errorNetwork";
  if (error.code === ACCOUNT_DELETING) return "errorDeleting";
  if (error.status === 503) return "errorUnavailable";

  const specific = keyForAction(action, error.status);
  if (specific !== undefined) return specific;
  if (error.status === 401) return "errorSession";
  if (error.code === "validation_error") return "errorValidation";
  return "errorGeneric";
}

function keyForAction(action: FailedAction, status: number): Key | undefined {
  switch (action) {
    case "login":
      return status === 401 ? "errorInvalidLogin" : undefined;
    case "signup":
      return status === 409 ? "errorEmailTaken" : undefined;
    case "deleteAccount":
      return status === 401 || status === 422 ? "errorIncorrectEntry" : undefined;
    case "saveSettings":
      return status === 403 ? "errorPremium" : undefined;
    default:
      return undefined;
  }
}
