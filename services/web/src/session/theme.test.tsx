import { fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { WORLDS } from "@/worlds";
import { defaultAnswer, noa, stubFetch } from "@/test/fixtures";
import { renderApp } from "@/test/renderApp";

describe("the world", () => {
  it("is one of the six worlds", () => {
    expect(WORLDS.map((world) => world.id)).toEqual([
      "aurora",
      "holographic",
      "bioluminescent",
      "pearl_pink",
      "lilac_nebula",
      "sky_glass",
    ]);
  });

  it("is set on <html> as data-theme when the account loads", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ theme: "pearl_pink" })));

    renderApp("/app/talk");

    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("pearl_pink"));
  });

  it("re-themes the whole app at once when a swatch is chosen, and saves it", async () => {
    const calls = stubFetch((call) => {
      if (call.method === "PATCH") {
        return { status: 200, json: noa({ theme: "holographic" }) };
      }
      return defaultAnswer(call, noa({ theme: "aurora" }));
    });
    renderApp("/app/settings");

    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("aurora"));
    const swatch = document.querySelector<HTMLElement>('.swatch[data-theme="holographic"]');
    expect(swatch).not.toBeNull();
    fireEvent.click(swatch as HTMLElement);

    expect(document.documentElement.dataset.theme).toBe("holographic");
    await waitFor(() =>
      expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
        theme: "holographic",
      }),
    );
  });
});
