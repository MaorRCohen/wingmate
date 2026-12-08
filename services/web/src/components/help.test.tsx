import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { defaultAnswer, noa, stubFetch } from "@/test/fixtures";
import { renderApp } from "@/test/renderApp";

const HELP_NAMES = /צריכ(ה|ים|ות) עזרה|צריך עזרה/;

describe("the help button", () => {
  it.each(["/app/talk", "/app/me", "/app/journey", "/app/settings", "/app/terms"])(
    "is on the app screen %s",
    async (path) => {
      stubFetch((call) => defaultAnswer(call, noa()));

      renderApp(path);

      expect(await screen.findByRole("button", { name: "צריכה עזרה עכשיו" })).toBeTruthy();
    },
  );

  it("is absent on the login", async () => {
    stubFetch((call) => defaultAnswer(call, null));

    renderApp("/login");

    await screen.findByRole("button", { name: "להתחבר" });
    expect(screen.queryByRole("button", { name: HELP_NAMES })).toBeNull();
  });

  it("is absent on the signup", async () => {
    stubFetch((call) => defaultAnswer(call, null));

    renderApp("/signup");

    await screen.findByRole("button", { name: "המשך" });
    expect(screen.queryByRole("button", { name: HELP_NAMES })).toBeNull();
  });

  it("is absent on the tutorial", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ onboarding_done: false })));

    renderApp("/welcome");

    await screen.findByRole("button", { name: "דלג" });
    expect(screen.queryByRole("button", { name: HELP_NAMES })).toBeNull();
  });

  it("follows the address form", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ address_form: "m" })));

    renderApp("/app/talk");

    expect(await screen.findByRole("button", { name: "צריך עזרה עכשיו" })).toBeTruthy();
  });

  it("opens a dialog that gives ער״ן as a call link", async () => {
    stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/talk");

    fireEvent.click(await screen.findByRole("button", { name: "צריכה עזרה עכשיו" }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("ער״ן");
    const call = screen.getByRole("link", { name: "ער״ן 1201" });
    expect(call.getAttribute("href")).toBe("tel:1201");
    await waitFor(() => expect(document.activeElement).toBe(call));
  });

  it("closes on Escape and gives the focus back to the button that opened it", async () => {
    stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/talk");
    const opener = await screen.findByRole("button", { name: "צריכה עזרה עכשיו" });
    opener.focus(); // a keyboard user has the button focused before opening the dialog
    fireEvent.click(opener);
    const dialog = await screen.findByRole("dialog");

    fireEvent(dialog, new Event("cancel", { cancelable: true }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.activeElement).toBe(opener);
  });
});
