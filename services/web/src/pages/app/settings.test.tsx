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
