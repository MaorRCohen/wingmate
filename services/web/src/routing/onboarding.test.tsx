import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { defaultAnswer, noa, QUESTIONS, stubFetch } from "@/test/fixtures";
import { currentPath, renderApp } from "@/test/renderApp";

describe("where an account goes (GET /me decides)", () => {
  it("sends a signed-out visitor from the app to the login", async () => {
    stubFetch((call) => defaultAnswer(call, null));

    renderApp("/app/talk");

    await waitFor(() => expect(currentPath()).toBe("/login"));
  });

  it("sends an account that has not finished the tutorial to the tutorial", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ onboarding_done: false })));

    renderApp("/app/talk");

    await waitFor(() => expect(currentPath()).toBe("/welcome"));
  });

  it("opens the app for an account that finished the tutorial", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ onboarding_done: true })));

    renderApp("/");

    await waitFor(() => expect(currentPath()).toBe("/app/talk"));
  });

  it("does not show the tutorial again once it is done", async () => {
    stubFetch((call) => defaultAnswer(call, noa({ onboarding_done: true })));

    renderApp("/welcome");

    await waitFor(() => expect(currentPath()).toBe("/app/talk"));
  });

  it("saves that the tutorial is done when it is skipped", async () => {
    const calls = stubFetch((call) => {
      if (call.method === "PATCH") {
        return { status: 200, json: noa({ onboarding_done: true }) };
      }
      return defaultAnswer(call, noa({ onboarding_done: false }));
    });
    renderApp("/welcome");

    fireEvent.click(await screen.findByRole("button", { name: "דלגי" }));

    await waitFor(() => expect(currentPath()).toBe("/app/talk"));
    const save = calls.find((call) => call.method === "PATCH");
    expect(save?.path).toBe("/me/preferences");
    expect(save?.body).toEqual({ onboarding_done: true });
  });
});

const NEXT = "הבא";
const GOT_IT = "הבנתי, ממשיכים";
const FIRST_QUESTION = QUESTIONS[0]?.text ?? "";

/** Walks the tutorial from its first card to the question list (card 3). */
async function openTourQuestions() {
  fireEvent.click(await screen.findByRole("button", { name: NEXT }));
  for (let step = 0; step < 3; step++) {
    fireEvent.click(screen.getByRole("button", { name: NEXT }));
  }
  fireEvent.click(screen.getByRole("button", { name: GOT_IT }));
  await screen.findByRole("button", { name: FIRST_QUESTION });
}

describe("the tutorial's question card (card 3)", () => {
  it("clicking a question in the tutorial goes to /app/me and shows the questionnaire", async () => {
    stubFetch((call) => {
      if (call.method === "PATCH") {
        return { status: 200, json: noa({ onboarding_done: true }) };
      }
      if (call.method === "GET" && call.path === "/questionnaire") {
        return {
          status: 200,
          json: { answered_count: 0, next_question: QUESTIONS[0], can_skip: false, answers: [] },
        };
      }
      return defaultAnswer(call, noa({ onboarding_done: false }));
    });
    renderApp("/welcome");
    await openTourQuestions();

    fireEvent.click(screen.getByRole("button", { name: FIRST_QUESTION }));

    await waitFor(() => expect(currentPath()).toBe("/app/me"));
    expect(await screen.findByRole("heading", { name: FIRST_QUESTION })).toBeTruthy();
  });
});
