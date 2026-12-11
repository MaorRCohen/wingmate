// "אני לפני הכל": the questionnaire card and the memories list. Synthetic data only: Noa.
// Every test stubs fetch; the network is never used.

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { noa, QUESTIONS, stubFetch, defaultAnswer, type Call } from "@/test/fixtures";
import { renderApp } from "@/test/renderApp";

const FIRST_ANSWER = {
  id: 101,
  question_id: 1,
  question_text: "שאלה ראשונה לדוגמה?",
  text: "תשובה קיימת",
  answered_at: "2026-12-01T10:00:00Z",
};

const MEMORIES = [
  memory("m1", "עברה דירה לפני חודשיים לשכונה חדשה"),
  memory("m2", "הולכת לחוג קרמיקה בשכונה"),
  memory("m3", "מעדיפה שיחות קצרות בערב"),
];

function memory(key: string, text: string) {
  return {
    key,
    kind: "fact",
    text,
    source: "from a conversation",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
  };
}

/** The questionnaire as the server sends it, with the answers given so far. */
function questionnaire(answers = [FIRST_ANSWER]) {
  return {
    answered_count: answers.length,
    next_question: QUESTIONS[1],
    can_skip: false,
    answers,
  };
}

/** Answers every call the me tab makes, and the extra ones the test passes in. */
function handler(extra: (call: Call) => { status: number; json?: unknown } | undefined = () => undefined) {
  return (call: Call) => {
    const special = extra(call);
    if (special !== undefined) return special;
    if (call.method === "GET" && call.path === "/questionnaire") {
      return { status: 200, json: questionnaire() };
    }
    return defaultAnswer(call, noa());
  };
}

/** The memory lines, in order (the navigation's own list items are not among them). */
function memoryRows(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>(".memory"));
}

/** The undo toast, when it is showing. */
function toast(): HTMLElement | null {
  return document.querySelector<HTMLElement>("output.toast");
}

/** Lets the pending fetch answers and the state they set settle. */
async function settle() {
  await act(async () => {
    for (let round = 0; round < 5; round += 1) await Promise.resolve();
  });
}

afterEach(() => {
  vi.useRealTimers();
});

describe("the questionnaire", () => {
  it("opens on the first unanswered question, with its number out of the total", async () => {
    stubFetch(handler());
    renderApp("/app/me");

    expect(await screen.findByText("שאלה 2 מתוך 6")).toBeTruthy();
    expect(screen.getByRole("heading", { name: QUESTIONS[1]?.text ?? "" })).toBeTruthy();
    expect(screen.getByText("ענית על 1 מתוך 6 · בקצב שלך")).toBeTruthy();
  });

  it("moves through the unanswered questions only, back and forth", async () => {
    stubFetch(handler());
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    // Question 1 is answered, so there is nothing before question 2.
    expect(screen.getByRole("button", { name: "→ קודמת" }).hasAttribute("disabled")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "הבאה ←" }));
    expect(screen.getByText("שאלה 3 מתוך 6")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "→ קודמת" }));
    expect(screen.getByText("שאלה 2 מתוך 6")).toBeTruthy();
  });

  it("saves the answer, then shows the next unanswered question with the saved note", async () => {
    const calls = stubFetch(
      handler((call) =>
        call.method === "POST" && call.path === "/questionnaire/answers"
          ? {
              status: 201,
              json: {
                id: 102,
                user_id: "u",
                question_id: 2,
                text: "תשובה חדשה",
                answered_at: "2026-12-09T10:00:00Z",
                findings: [],
              },
            }
          : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    fireEvent.change(screen.getByRole("textbox", { name: "התשובה שלי" }), {
      target: { value: "  תשובה חדשה  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "לשמור" }));

    await waitFor(() => expect(screen.getByText("שאלה 3 מתוך 6")).toBeTruthy());
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      question_id: 2,
      text: "תשובה חדשה",
    });
    expect(screen.getByText("✓ נשמר")).toBeTruthy();
    expect(screen.getByText("התשובות שלי (2)")).toBeTruthy();
  });

  it("keeps save disabled while the answer is blank", async () => {
    stubFetch(handler());
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    fireEvent.change(screen.getByRole("textbox", { name: "התשובה שלי" }), { target: { value: "   " } });

    expect(screen.getByRole("button", { name: "לשמור" }).hasAttribute("disabled")).toBe(true);
  });

  it("keeps the typed text when moving away and back", async () => {
    stubFetch(handler());
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    fireEvent.change(screen.getByRole("textbox", { name: "התשובה שלי" }), { target: { value: "טיוטה" } });
    fireEvent.click(screen.getByRole("button", { name: "הבאה ←" }));
    fireEvent.click(screen.getByRole("button", { name: "→ קודמת" }));

    expect((screen.getByRole("textbox", { name: "התשובה שלי" }) as HTMLTextAreaElement).value).toBe("טיוטה");
  });

  it("folds the answers given so far under the card", async () => {
    stubFetch(handler());
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    const folded = screen.getByText("התשובות שלי (1)").closest("details");
    expect(folded).not.toBeNull();
    expect(within(folded as HTMLElement).getByText("תשובה קיימת")).toBeTruthy();
  });

  it("shows the questionnaire's own message when the save is refused", async () => {
    stubFetch(
      handler((call) =>
        call.method === "POST" ? { status: 503, json: { error: { code: "service_unavailable", message: "x", request_id: "r" } } } : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    fireEvent.change(screen.getByRole("textbox", { name: "התשובה שלי" }), { target: { value: "תשובה" } });
    fireEvent.click(screen.getByRole("button", { name: "לשמור" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toBe("השירות לא זמין כרגע, נסו שוב בעוד רגע");
    expect(screen.getByText("שאלה 2 מתוך 6")).toBeTruthy();
  });
});

const SECOND_ANSWER = {
  id: 103,
  question_id: 3,
  question_text: "שאלה שלישית לדוגמה?",
  text: "תשובה שלישית",
  answered_at: "2026-12-03T10:00:00Z",
};

/** The answer's own line in the folded list, for the text the test is about. */
function itemOf(element: HTMLElement): HTMLElement {
  const item = element.closest<HTMLElement>(".answers-folded__item");
  if (item === null) throw new Error("not inside an answer");
  return item;
}

describe("editing an answer", () => {
  it("gives each answer a pencil that opens its text for editing, with save and cancel", async () => {
    stubFetch(
      handler((call) =>
        call.path === "/questionnaire" ? { status: 200, json: questionnaire([FIRST_ANSWER, SECOND_ANSWER]) } : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");
    fireEvent.click(screen.getByText("התשובות שלי (2)"));

    const pencils = screen.getAllByRole("button", { name: "לערוך את התשובה" });
    expect(pencils).toHaveLength(2);
    fireEvent.click(pencils[0] as HTMLElement);

    const field = screen.getByRole("textbox", { name: "עריכת התשובה" }) as HTMLTextAreaElement;
    expect(field.value).toBe("תשובה קיימת");
    expect(within(itemOf(field)).getByRole("button", { name: "לשמור" })).toBeTruthy();
    expect(within(itemOf(field)).getByRole("button", { name: "ביטול" })).toBeTruthy();
  });

  it("has one answer in edit at a time: opening another closes the first", async () => {
    stubFetch(
      handler((call) =>
        call.path === "/questionnaire" ? { status: 200, json: questionnaire([FIRST_ANSWER, SECOND_ANSWER]) } : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");
    fireEvent.click(screen.getByText("התשובות שלי (2)"));

    const pencils = screen.getAllByRole("button", { name: "לערוך את התשובה" });
    fireEvent.click(pencils[0] as HTMLElement);
    fireEvent.click(pencils[1] as HTMLElement);

    const fields = screen.getAllByRole("textbox", { name: "עריכת התשובה" });
    expect(fields).toHaveLength(1);
    expect((fields[0] as HTMLTextAreaElement).value).toBe("תשובה שלישית");
    expect(itemOf(fields[0] as HTMLElement).textContent).toContain("שאלה שלישית לדוגמה?");
  });

  it("saves the new text, shows the saved note under that answer, and sends the question and the text", async () => {
    const calls = stubFetch(
      handler((call) =>
        call.method === "POST" && call.path === "/questionnaire/answers"
          ? {
              status: 201,
              json: { id: 101, question_id: 1, text: "תשובה מעודכנת", answered_at: "2026-12-10T10:00:00Z" },
            }
          : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");
    fireEvent.click(screen.getByText("התשובות שלי (1)"));

    fireEvent.click(screen.getByRole("button", { name: "לערוך את התשובה" }));
    const field = screen.getByRole("textbox", { name: "עריכת התשובה" });
    fireEvent.change(field, { target: { value: "  תשובה מעודכנת  " } });
    fireEvent.click(within(itemOf(field)).getByRole("button", { name: "לשמור" }));

    await waitFor(() => expect(screen.queryByRole("textbox", { name: "עריכת התשובה" })).toBeNull());
    const item = itemOf(screen.getByText("תשובה מעודכנת"));
    expect(within(item).getByText("✓ נשמר")).toBeTruthy();
    expect(calls.filter((call) => call.method === "POST").at(-1)?.body).toEqual({
      question_id: 1,
      text: "תשובה מעודכנת",
    });
  });

  it("cancel drops the change and sends nothing", async () => {
    const calls = stubFetch(handler());
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");
    fireEvent.click(screen.getByText("התשובות שלי (1)"));

    fireEvent.click(screen.getByRole("button", { name: "לערוך את התשובה" }));
    const field = screen.getByRole("textbox", { name: "עריכת התשובה" });
    fireEvent.change(field, { target: { value: "משהו אחר" } });
    fireEvent.click(within(itemOf(field)).getByRole("button", { name: "ביטול" }));

    expect(screen.queryByRole("textbox", { name: "עריכת התשובה" })).toBeNull();
    expect(screen.getByText("תשובה קיימת")).toBeTruthy();
    expect(calls.some((call) => call.method === "POST")).toBe(false);
  });

  it("keeps the edit open with its text when the save is refused", async () => {
    stubFetch(
      handler((call) =>
        call.method === "POST" ? { status: 503, json: { error: { code: "service_unavailable", message: "x", request_id: "r" } } } : undefined,
      ),
    );
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");
    fireEvent.click(screen.getByText("התשובות שלי (1)"));

    fireEvent.click(screen.getByRole("button", { name: "לערוך את התשובה" }));
    const field = screen.getByRole("textbox", { name: "עריכת התשובה" });
    fireEvent.change(field, { target: { value: "ניסיון" } });
    fireEvent.click(within(itemOf(field)).getByRole("button", { name: "לשמור" }));

    expect(await screen.findByText("השירות לא זמין כרגע, נסו שוב בעוד רגע")).toBeTruthy();
    expect((screen.getByRole("textbox", { name: "עריכת התשובה" }) as HTMLTextAreaElement).value).toBe("ניסיון");
  });
});

describe("the inner switch", () => {
  it("switches between the questionnaire and what the assistant knows", async () => {
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: MEMORIES } : undefined)));
    renderApp("/app/me");
    await screen.findByText("שאלה 2 מתוך 6");

    fireEvent.click(screen.getByRole("button", { name: "מה Wingmate יודע עליי" }));

    expect(await screen.findByText(MEMORIES[0]?.text ?? "")).toBeTruthy();
    expect(screen.getByRole("button", { name: "מה Wingmate יודע עליי" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "השאלון" }).getAttribute("aria-pressed")).toBe("false");
  });
});

describe("what the assistant knows", () => {
  it("lists the memories as plain lines, with the privacy line above them", async () => {
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: MEMORIES } : undefined)));
    renderApp("/app/me?view=memories");

    expect(await screen.findByText(MEMORIES[2]?.text ?? "")).toBeTruthy();
    expect(memoryRows()).toHaveLength(3);
    expect(screen.getByText(/המידע שלך שמור אצלנו ולא נמכר לאף אחד/)).toBeTruthy();
  });

  it("says so when there is nothing yet", async () => {
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: [] } : undefined)));
    renderApp("/app/me?view=memories");

    expect(await screen.findByText("עוד לא שמרתי שום דבר. אחרי שנדבר, מה שאני לומד יופיע כאן")).toBeTruthy();
  });

  it("edits a memory in place and saves the new words", async () => {
    const calls = stubFetch(
      handler((call) => {
        if (call.path === "/memories") return { status: 200, json: MEMORIES };
        if (call.method === "PATCH") return { status: 200, json: { ...memory("m1", "ערך"), text: "עברה לשכונה חדשה" } };
        return undefined;
      }),
    );
    renderApp("/app/me?view=memories");
    await screen.findByText(MEMORIES[0]?.text ?? "");

    fireEvent.click(screen.getAllByRole("button", { name: "לערוך" })[0] as HTMLElement);
    fireEvent.change(screen.getByRole("textbox", { name: "עריכת הזיכרון" }), {
      target: { value: "עברה לשכונה חדשה" },
    });
    fireEvent.click(screen.getByRole("button", { name: "שמירה" }));

    expect(await screen.findByText("עברה לשכונה חדשה")).toBeTruthy();
    expect(calls.find((call) => call.method === "PATCH")).toMatchObject({
      path: "/memories/m1",
      body: { text: "עברה לשכונה חדשה" },
    });
  });

  it("cancelling an edit keeps the memory as it was", async () => {
    const calls = stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: MEMORIES } : undefined)));
    renderApp("/app/me?view=memories");
    await screen.findByText(MEMORIES[0]?.text ?? "");

    fireEvent.click(screen.getAllByRole("button", { name: "לערוך" })[0] as HTMLElement);
    fireEvent.click(screen.getByRole("button", { name: "ביטול" }));

    expect(screen.getByText(MEMORIES[0]?.text ?? "")).toBeTruthy();
    expect(calls.filter((call) => call.method === "PATCH")).toEqual([]);
  });

  it("removes at once, shows the undo, and sends the delete only after five seconds", async () => {
    const calls = stubFetch(
      handler((call) => {
        if (call.path === "/memories") return { status: 200, json: MEMORIES };
        if (call.method === "DELETE") return { status: 204 };
        return undefined;
      }),
    );
    renderApp("/app/me?view=memories");
    await screen.findByText(MEMORIES[1]?.text ?? "");

    vi.useFakeTimers();
    fireEvent.click(screen.getAllByRole("button", { name: "למחוק" })[1] as HTMLElement);

    expect(screen.queryByText(MEMORIES[1]?.text ?? "")).toBeNull();
    expect(toast()?.textContent).toContain("נמחק");
    await act(async () => {
      vi.advanceTimersByTime(4900);
    });
    await settle();
    expect(calls.filter((call) => call.method === "DELETE")).toEqual([]);

    await act(async () => {
      vi.advanceTimersByTime(200);
    });
    await settle();
    expect(calls.filter((call) => call.method === "DELETE")).toEqual([
      { method: "DELETE", path: "/memories/m2", body: undefined },
    ]);
  });

  it("undo puts the memory back where it was, and sends nothing", async () => {
    const calls = stubFetch(
      handler((call) => (call.path === "/memories" ? { status: 200, json: MEMORIES } : undefined)),
    );
    renderApp("/app/me?view=memories");
    await screen.findByText(MEMORIES[1]?.text ?? "");

    fireEvent.click(screen.getAllByRole("button", { name: "למחוק" })[1] as HTMLElement);
    fireEvent.click(screen.getByRole("button", { name: "ביטול" }));

    const texts = memoryRows().map((row) => row.textContent ?? "");
    expect(texts.map((text) => text.includes(MEMORIES[1]?.text ?? ""))).toEqual([false, true, false]);
    expect(toast()).toBeNull();
    await settle();
    expect(calls.filter((call) => call.method === "DELETE")).toEqual([]);
  });
});

/** A memory from one source, with its created and updated times (the updated time defaults to the created). */
function sourced(key: string, text: string, source: string, created: string, updated = created) {
  return { ...memory(key, text), source, created_at: created, updated_at: updated };
}

/** The chip text (or null when there is none) and the day, as the line shows them. */
function metaOf(row: HTMLElement) {
  return {
    chip: row.querySelector(".memory__chip")?.textContent ?? null,
    day: row.querySelector("time")?.textContent ?? null,
  };
}

describe("where a memory came from, and its day", () => {
  it("shows the chip for each source in the form the user chose, and the day in Israel time", async () => {
    const SOURCES = [
      sourced("s1", "נועה פתחה שיחה עם השכנה", "from a conversation", "2026-11-30T23:30:00Z"),
      sourced("s2", "אוהבת ללכת לים בשקיעה", "from you", "2026-12-07T08:00:00Z"),
    ];
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: SOURCES } : undefined)));
    renderApp("/app/me?view=memories");
    await screen.findByText("נועה פתחה שיחה עם השכנה");

    const [conversation, tip] = memoryRows();
    // 23:30 UTC on 30 November is already 1 December in Israel: the day is read there.
    expect(metaOf(conversation as HTMLElement)).toEqual({ chip: "🧠 הבנתי מהשיחה", day: "1 בדצמבר" });
    expect(metaOf(tip as HTMLElement)).toEqual({ chip: "💬 סיפרת לי בשיחה", day: "7 בדצמבר" });
  });

  it("uses the plural form of the chip for a user who is addressed in the plural", async () => {
    const SOURCES = [sourced("s1", "אוהבת ללכת לים בשקיעה", "from you", "2026-12-07T08:00:00Z")];
    stubFetch(
      handler((call) => {
        if (call.path === "/me") return { status: 200, json: noa({ address_form: "p" }) };
        if (call.path === "/memories") return { status: 200, json: SOURCES };
        return undefined;
      }),
    );
    renderApp("/app/me?view=memories");
    await screen.findByText("אוהבת ללכת לים בשקיעה");

    expect(metaOf(memoryRows()[0] as HTMLElement).chip).toBe("💬 סיפרתם לי בשיחה");
  });

  it("an edited memory shows the correction and the day it was corrected, not the day it was saved", async () => {
    const SOURCES = [
      sourced("s1", "לשים לב לרגעים קטנים של חום", "edited by you", "2026-12-01T10:00:00Z", "2026-12-09T10:00:00Z"),
    ];
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: SOURCES } : undefined)));
    renderApp("/app/me?view=memories");
    await screen.findByText("לשים לב לרגעים קטנים של חום");

    expect(metaOf(memoryRows()[0] as HTMLElement)).toEqual({ chip: "✏️ תיקנת", day: "9 בדצמבר" });
  });

  it("a source the app does not know gets no chip, only the day", async () => {
    const SOURCES = [sourced("s1", "זיכרון ממקור לא ידוע", "from somewhere new", "2026-12-05T10:00:00Z")];
    stubFetch(handler((call) => (call.path === "/memories" ? { status: 200, json: SOURCES } : undefined)));
    renderApp("/app/me?view=memories");
    await screen.findByText("זיכרון ממקור לא ידוע");

    expect(metaOf(memoryRows()[0] as HTMLElement)).toEqual({ chip: null, day: "5 בדצמבר" });
  });
});
