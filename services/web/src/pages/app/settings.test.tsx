import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { defaultAnswer, noa, stubFetch } from "@/test/fixtures";
import { renderApp } from "@/test/renderApp";

describe("the Premium row", () => {
  it("has no switch: it opens a dialog that says Premium is not there yet", async () => {
    const calls = stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/settings");

    const row = await screen.findByRole("button", { name: /^Premium ✨/ });
    expect(screen.queryByRole("switch", { name: /Premium/ })).toBeNull();

    fireEvent.click(row);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Wingmate Premium ✨" })).toBeTruthy();
    expect(dialog.textContent).toContain("יותר זמן לדבר בכל שבוע");
    expect(dialog.textContent).toContain("כרגע זו גרסת דמו, ופרימיום עוד לא קיים באמת");
    expect(calls.filter((call) => call.method === "PATCH")).toEqual([]);
  });

  it("closes with the centred button, and saves nothing", async () => {
    const calls = stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/settings");

    fireEvent.click(await screen.findByRole("button", { name: /^Premium ✨/ }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "סגירה" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.filter((call) => call.method === "PATCH")).toEqual([]);
  });
});

describe("the avatar picker", () => {
  const TILES = [
    "הבועה",
    "אריה",
    "לביאה",
    "דולפין",
    "תוכי",
    "כלב",
    "חתול",
    "ארנב",
    "ינשוף",
    "צב",
    "סוס",
    "פינגווין",
  ];

  it("offers the orb and the eleven animals as twelve tiles, the chosen one pressed", async () => {
    stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/settings");

    const group = await screen.findByRole("group", { name: "הדמות שלי" });
    const tiles = within(group).getAllByRole("button");

    expect(tiles.map((tile) => tile.textContent)).toEqual(TILES);
    expect(within(group).getByRole("button", { name: "הבועה" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByText("החיות מגיעות בקרוב")).toBeNull();
  });

  it("saves a choice at once, with one PATCH, and presses it", async () => {
    const calls = stubFetch((call) =>
      call.method === "PATCH"
        ? { status: 200, json: noa({ avatar: "dolphin" }) }
        : defaultAnswer(call, noa()),
    );
    renderApp("/app/settings");
    const group = await screen.findByRole("group", { name: "הדמות שלי" });

    fireEvent.click(within(group).getByRole("button", { name: "דולפין" }));

    await waitFor(() =>
      expect(within(group).getByRole("button", { name: "דולפין" }).getAttribute("aria-pressed")).toBe("true"),
    );
    expect(calls.filter((call) => call.method === "PATCH")).toEqual([
      { method: "PATCH", path: "/me/preferences", body: { avatar: "dolphin" } },
    ]);
  });

  it("puts the old choice back and says so when the save fails", async () => {
    stubFetch((call) =>
      call.method === "PATCH"
        ? { status: 500, json: { error: { code: "internal", message: "boom", request_id: "r" } } }
        : defaultAnswer(call, noa()),
    );
    renderApp("/app/settings");
    const group = await screen.findByRole("group", { name: "הדמות שלי" });

    fireEvent.click(within(group).getByRole("button", { name: "סוס" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(within(group).getByRole("button", { name: "הבועה" }).getAttribute("aria-pressed")).toBe("true");
    expect(within(group).getByRole("button", { name: "סוס" }).getAttribute("aria-pressed")).toBe("false");
  });
});
