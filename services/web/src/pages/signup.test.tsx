import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { defaultAnswer, noa, stubFetch } from "@/test/fixtures";
import { currentPath, renderApp } from "@/test/renderApp";
import { chooseOnWheel } from "@/test/wheels";


describe("signup, step 1", () => {
  it("changes the greeting live with the form chosen, before there is an account", async () => {
    stubFetch((call) => defaultAnswer(call, null));
    renderApp("/signup");

    expect(await screen.findByRole("heading", { name: "ברוכים הבאים" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "נקבה" }));
    expect(screen.getByRole("heading", { name: "ברוכה הבאה" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "זכר" }));
    expect(screen.getByRole("heading", { name: "ברוך הבא" })).toBeTruthy();
  });

  it("labels the optional name field, which sits above the three choices", async () => {
    stubFetch((call) => defaultAnswer(call, null));
    renderApp("/signup");

    const name = await screen.findByLabelText("איך לקרוא לכם? (רשות)");
    const group = screen.getByRole("group", { name: "איך נוח לכם שאפנה אליכם?" });
    expect(name.compareDocumentPosition(group) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("signup, step 2", () => {
  it("sends the chosen form and the name, then goes to the tutorial", async () => {
    const calls = stubFetch((call) => {
      if (call.method === "POST" && call.path === "/auth/signup") {
        return { status: 201, json: noa({ onboarding_done: false }) };
      }
      return defaultAnswer(call, null);
    });
    renderApp("/signup");

    fireEvent.change(await screen.findByLabelText("איך לקרוא לכם? (רשות)"), {
      target: { value: "  נועה  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "נקבה" }));
    fireEvent.click(screen.getByRole("button", { name: "המשיכי" }));

    fireEvent.change(screen.getByLabelText("אימייל"), { target: { value: "noa@example.com" } });
    fireEvent.change(screen.getByLabelText("סיסמה (לפחות 8 תווים)"), {
      target: { value: "noa-synthetic-password" },
    });
    chooseBirthDate();
    fireEvent.click(screen.getByLabelText("אני מעל גיל 18"));
    fireEvent.click(screen.getByLabelText(/קראתי ואני מסכימה/));
    fireEvent.click(screen.getByRole("button", { name: "להתחיל" }));

    await waitFor(() => expect(currentPath()).toBe("/welcome"));
    const signup = calls.find((call) => call.path === "/auth/signup");
    expect(signup?.body).toEqual({
      email: "noa@example.com",
      password: "noa-synthetic-password",
      birth_date: "1995-06-14",
      confirm_18: true,
      consent: true,
      reminder_consent: false,
      address_form: "f",
      display_name: "נועה",
    });
  });

  it("shows the server's error in Hebrew when the email is taken", async () => {
    stubFetch((call) => {
      if (call.path === "/auth/signup") {
        return {
          status: 409,
          json: {
            error: {
              code: "conflict",
              message: "An account with this email already exists",
              request_id: "r",
            },
          },
        };
      }
      return defaultAnswer(call, null);
    });
    renderApp("/signup");

    fireEvent.click(await screen.findByRole("button", { name: "המשיכו" }));
    fireEvent.change(screen.getByLabelText("אימייל"), { target: { value: "noa@example.com" } });
    fireEvent.change(screen.getByLabelText("סיסמה (לפחות 8 תווים)"), {
      target: { value: "noa-synthetic-password" },
    });
    chooseBirthDate();
    fireEvent.click(screen.getByLabelText("אני מעל גיל 18"));
    fireEvent.click(screen.getByLabelText(/קראתי ואני מסכימ/));
    fireEvent.click(screen.getByRole("button", { name: "להתחיל" }));

    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent",
      "כבר יש חשבון עם האימייל הזה",
    );
  });
});

/** 14 June 1995, chosen on the three wheels. */
function chooseBirthDate() {
  chooseOnWheel("יום", "14");
  chooseOnWheel("חודש", "יוני");
  chooseOnWheel("שנה", "1995");
}
