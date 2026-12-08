// Turns a failed request into one Hebrew sentence. The choice is made by what the user was doing
// (the action) and the HTTP status, because one status means different things in different actions:
// 409 is "email taken" at signup and "the account is being deleted" when settings are saved. The
// server's message text is never read, so a change of wording on the server cannot change what the
// user sees.

import type { Key } from "../i18n/he";
import { ApiError, NETWORK_ERROR } from "./client";

/** What the user was doing when the request failed. */
export type FailedAction = "login" | "signup" | "deleteAccount" | "saveSettings" | "other";

/** The dictionary key of the sentence to show for a failed request. */
export function errorKey(error: unknown, action: FailedAction): Key {
  if (!(error instanceof ApiError)) return "errorGeneric";
  if (error.code === NETWORK_ERROR) return "errorNetwork";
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
      if (status === 401 || status === 422) return "errorIncorrectEntry";
      return status === 409 ? "errorDeleting" : undefined;
    case "saveSettings":
      if (status === 403) return "errorPremium";
      return status === 409 ? "errorDeleting" : undefined;
    default:
      return undefined;
  }
}
