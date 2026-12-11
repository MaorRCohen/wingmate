import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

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

    await screen.findByRole("button", { name: "המשיכו" });
    expect(screen.queryByRole("button", { name: HELP_NAMES })).toBeNull();
  });

  it("is absent on the tutorial", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ onboarding_done: false })));

    renderApp("/welcome");

    await screen.findByRole("button", { name: "דלגי" });
    expect(screen.queryByRole("button", { name: HELP_NAMES })).toBeNull();
  });

  it("follows the address form", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ address_form: "m" })));

    renderApp("/app/talk");

    expect(await screen.findByRole("button", { name: "צריך עזרה עכשיו" })).toBeTruthy();
  });

  it("opens a dialog with ער\"ן's help page in a new tab, and the call link", async () => {
    stubFetch((call) => defaultAnswer(call, noa()));
    renderApp("/app/talk");

    fireEvent.click(await screen.findByRole("button", { name: "צריכה עזרה עכשיו" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "צריכה עזרה עכשיו?" })).toBeTruthy();
    expect(dialog.textContent).toContain('ער"ן, עזרה ראשונה נפשית');
    const site = within(dialog).getByRole("link", { name: 'לקבל עזרה באתר ער"ן' });
    expect(site.getAttribute("href")).toBe("https://www.eran.org.il/online-emotional-help/");
    expect(site.getAttribute("target")).toBe("_blank");
    expect(site.getAttribute("rel")).toBe("noopener noreferrer");
    const call = within(dialog).getByRole("link", { name: "להתקשר ל-1201" });
    expect(call.getAttribute("href")).toBe("tel:1201");
    // Only ער"ן's number is in the dialog.
    expect(dialog.textContent?.match(/\d+/g)).toEqual(["1201"]);
    await waitFor(() => expect(document.activeElement).toBe(site));
  });

  it("follows the address form in its title", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ address_form: "m" })));
    renderApp("/app/talk");

    fireEvent.click(await screen.findByRole("button", { name: "צריך עזרה עכשיו" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "צריך עזרה עכשיו?" })).toBeTruthy();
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

/** The desktop layout: every media query matches, so the 1024px rail is on. */
function stubDesktop() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

describe("the help button and the AI label by layout", () => {
  it("sit at the foot of the rail on desktop, not in the content", async () => {
    stubDesktop();
    stubFetch((call) => defaultAnswer(call, noa()));

    renderApp("/app/talk");

    const help = await screen.findByRole("button", { name: "צריכה עזרה עכשיו" });
    const rail = document.querySelector("aside.rail");
    expect(rail?.contains(help)).toBe(true);
    expect(rail?.querySelector(".ai-note")?.textContent).toBe("Wingmate הוא AI, לא מטפל מוסמך");
    expect(document.querySelector(".app__header")).toBeNull();
    expect(document.querySelectorAll(".ai-note")).toHaveLength(1);
  });

  it("stay in the header and above the tab bar on mobile", async () => {
    stubFetch((call) => defaultAnswer(call, noa()));

    renderApp("/app/talk");

    const help = await screen.findByRole("button", { name: "צריכה עזרה עכשיו" });
    expect(document.querySelector(".app__header")?.contains(help)).toBe(true);
    expect(document.querySelector(".rail__foot")).toBeNull();
    expect(document.querySelectorAll(".ai-note")).toHaveLength(1);
  });
});
