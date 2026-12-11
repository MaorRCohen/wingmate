// The one place that talks to the API: an answer with no body (202, 204) is not a JSON error.

import { afterEach, describe, expect, it, vi } from "vitest";

import { request } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("request", () => {
  it("resolves with nothing for an empty 202, as the progress email's request sends", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(null, { status: 202 }))));

    await expect(request("/me/progress-email", { method: "POST" })).resolves.toBeUndefined();
  });
});
