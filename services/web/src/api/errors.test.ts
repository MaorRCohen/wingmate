import { describe, expect, it } from "vitest";

import type { Key } from "@/i18n/he";

import { ApiError, NETWORK_ERROR } from "./client";
import { errorKey, type FailedAction } from "./errors";

const failure = (status: number, code = "http_error") => new ApiError(status, code, "");

describe("errorKey: the sentence follows the action and the status", () => {
  it.each<[string, FailedAction, number, Key]>([
    ["a wrong login", "login", 401, "errorInvalidLogin"],
    ["an email already taken at signup", "signup", 409, "errorEmailTaken"],
    ["a wrong password when deleting", "deleteAccount", 401, "errorIncorrectEntry"],
    ["a missing password when deleting", "deleteAccount", 422, "errorIncorrectEntry"],
    ["Premium refused in settings", "saveSettings", 403, "errorPremium"],
  ])("%s", (_case, action, status, expected) => {
    expect(errorKey(failure(status), action)).toBe(expected);
  });

  it.each<[string, FailedAction]>([
    ["a deletion already under way", "deleteAccount"],
    ["a deletion already under way while saving settings", "saveSettings"],
    ["a deletion already under way on another action", "other"],
  ])("%s says the account is being deleted, by its own code", (_case, action) => {
    expect(errorKey(failure(409, "account_deleting"), action)).toBe("errorDeleting");
  });

  it("does not call any other 409 a deletion", () => {
    expect(errorKey(failure(409, "conflict"), "deleteAccount")).toBe("errorGeneric");
    expect(errorKey(failure(409, "conflict"), "saveSettings")).toBe("errorGeneric");
  });

  it("gives the same sentence whatever the server's wording is", () => {
    const reworded = new ApiError(401, "unauthorized", "a sentence the server may change");

    expect(errorKey(reworded, "login")).toBe("errorInvalidLogin");
  });

  it("says the service is unavailable for any action on a 503", () => {
    for (const action of ["login", "signup", "deleteAccount", "saveSettings", "other"] as const) {
      expect(errorKey(failure(503, "service_unavailable"), action)).toBe("errorUnavailable");
    }
  });

  it("says there is no connection when the request never reached the server", () => {
    expect(errorKey(new ApiError(0, NETWORK_ERROR, ""), "login")).toBe("errorNetwork");
  });

  it("asks the user to sign in again for a 401 that the action does not explain", () => {
    expect(errorKey(failure(401, "unauthorized"), "other")).toBe("errorSession");
    expect(errorKey(failure(401, "unauthorized"), "saveSettings")).toBe("errorSession");
  });

  it("shows the validation sentence for a 422 the action does not explain", () => {
    expect(errorKey(failure(422, "validation_error"), "signup")).toBe("errorValidation");
  });

  it("falls back to the generic sentence for anything else", () => {
    expect(errorKey(failure(500, "internal_error"), "other")).toBe("errorGeneric");
    expect(errorKey(new Error("not an API error"), "login")).toBe("errorGeneric");
  });
});
