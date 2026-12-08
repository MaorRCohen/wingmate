import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PasswordField } from "./PasswordField";

function renderInForm() {
  render(
    <form
      onSubmit={(event) => {
        event.preventDefault(); // the test only needs the submit; nothing is sent
      }}
    >
      <PasswordField label="סיסמה" name="password" />
      <button type="submit">שליחה</button>
    </form>,
  );
}

describe("the password's show and hide button", () => {
  it("starts hidden, and says what a press will do", () => {
    renderInForm();

    expect(screen.getByLabelText("סיסמה").getAttribute("type")).toBe("password");
    const eye = screen.getByRole("button", { name: "להציג סיסמה" });
    expect(eye.getAttribute("aria-pressed")).toBe("false");
  });

  it("toggles the password in and out of sight", () => {
    renderInForm();
    const input = screen.getByLabelText("סיסמה");

    fireEvent.click(screen.getByRole("button", { name: "להציג סיסמה" }));
    expect(input.getAttribute("type")).toBe("text");
    const hide = screen.getByRole("button", { name: "להסתיר סיסמה" });
    expect(hide.getAttribute("aria-pressed")).toBe("true");

    fireEvent.click(hide);
    expect(input.getAttribute("type")).toBe("password");
  });

  it("is hidden again once the form is submitted", () => {
    renderInForm();
    fireEvent.click(screen.getByRole("button", { name: "להציג סיסמה" }));

    fireEvent.click(screen.getByRole("button", { name: "שליחה" }));

    expect(screen.getByLabelText("סיסמה").getAttribute("type")).toBe("password");
    expect(screen.getByRole("button", { name: "להציג סיסמה" }).getAttribute("aria-pressed")).toBe(
      "false",
    );
  });
});
