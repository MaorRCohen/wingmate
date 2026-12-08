// Turns a failed request into one Hebrew sentence. The server's own message is matched first, since
// one code (409) covers several cases. Anything unknown gets a generic line, never the raw text.

import type { Key } from "../i18n/he";
import { ApiError, NETWORK_ERROR } from "./client";

const BY_SERVER_MESSAGE: Readonly<Record<string, Key>> = {
  "An account with this email already exists": "errorEmailTaken",
  "You must be 18 or older to use Wingmate": "errorTooYoung",
  "Invalid email or password": "errorInvalidLogin",
  "Password is incorrect": "errorWrongPassword",
  "account is being deleted": "errorDeleting",
  "Please try again in a moment": "errorUnavailable",
  "Knowledge service is unavailable": "errorUnavailable",
  "Changing Premium is not available here": "errorPremium",
  "Session is invalid or has expired": "errorSession",
  "Not signed in": "errorSession",
};

/** The dictionary key of the message to show for a failed request. */
export function errorKey(error: unknown): Key {
  if (!(error instanceof ApiError)) {
    return "errorGeneric";
  }
  if (error.code === NETWORK_ERROR) {
    return "errorNetwork";
  }
  const known = BY_SERVER_MESSAGE[error.serverMessage];
  if (known !== undefined) {
    return known;
  }
  if (error.status === 503) {
    return "errorUnavailable";
  }
  if (error.code === "validation_error") {
    return "errorValidation";
  }
  return "errorGeneric";
}
