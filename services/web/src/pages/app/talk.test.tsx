// The talk tab with the API mocked (no network): the start screen, a conversation, the stop, the
// 10-minute notice, the week's end, the pause and the errors. Synthetic data only (Noa).

import { fireEvent, screen, waitFor, within, act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Budget, Citation, HistoryMessage, WeekSummary } from "@/api/types";
import { type Answer, type Call, defaultAnswer, noa, stubFetch } from "@/test/fixtures";
import { renderApp } from "@/test/renderApp";

const PART = "00000000-0000-4000-8000-0000000000a1";
const WEEK = "00000000-0000-4000-8000-0000000000b1";
// Wednesday 9 December 2026, morning in Jerusalem. The reset (next_reset_at) is Thursday.
const NOW = new Date("2026-12-09T10:00:00+02:00");

const OPEN_BUDGET: Budget = {
  minutes_left: 34,
  next_reset_at: "2026-12-10T00:00:00+02:00",
  active_part_id: null,
  week_closed: false,
};

const REPLY = {
  type: "reply",
  text: "בסדר, אני איתך",
  show_discreet_line: false,
  minutes_left: 33,
  week_closed: false,
  citations: [],
  week_end_message: null,
  time_notice: null,
} as const;

const RESEARCH: Citation = {
  id: "R1",
  kind: "research",
  title: "לעבוד על הפרשנות של מצבים חברתיים",
  url: "https://doi.org/10.1000/example",
  evidence_level: "high",
  excerpt: "חוקרים אספו את כל הניסויים שבדקו דרכים להפחית בדידות",
};

type Server = {
  budget: Budget;
  weeks: WeekSummary[];
  messages: HistoryMessage[];
  chat?: (message: string) => Answer | Promise<Answer>;
  checkIn?: (score: number) => Answer;
  pause?: () => Answer;
};

/** The backend the tab talks to. Everything else falls back to the shared defaults. */
function backend(server: Server): Call[] {
  return stubFetch((call) => {
    const { method, path } = call;
    if (method === "GET" && path === "/me") return { status: 200, json: noa() };
    if (method === "GET" && path === "/budget") return { status: 200, json: server.budget };
    if (method === "GET" && path === "/history/weeks") return { status: 200, json: server.weeks };
    if (method === "GET" && path === `/history/weeks/${WEEK}`) {
      return { status: 200, json: { messages: server.messages } };
    }
    if (method === "POST" && path === "/parts") {
      server.budget = { ...server.budget, active_part_id: PART };
      return { status: 201, json: { id: PART, status: "active", started_at: NOW, ended_at: null } };
    }
    if (method === "POST" && path === "/chat") {
      const message = (call.body as { message: string }).message;
      return server.chat ? server.chat(message) : { status: 200, json: REPLY };
    }
    if (method === "POST" && path === "/safety/check-in") {
      const score = (call.body as { score: number }).score;
      return server.checkIn ? server.checkIn(score) : { status: 404, json: undefined };
    }
    if (method === "POST" && path === `/parts/${PART}/pause`) {
      return server.pause ? server.pause() : { status: 200, json: { id: PART, status: "paused" } };
    }
    return defaultAnswer(call, noa());
  });
}

const openDay = (overrides: Partial<Budget> = {}, server: Partial<Server> = {}): Server => ({
  budget: { ...OPEN_BUDGET, ...overrides },
  weeks: [],
  messages: [],
  ...server,
});

const chatIsOpen = () => screen.findByRole("textbox", { name: "הודעה" });

function say(text: string) {
  fireEvent.change(screen.getByRole("textbox", { name: "הודעה" }), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "שליחה" }));
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(NOW);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("the start screen", () => {
  it("greets a first-time visitor, with the first-time sentence and the start button", async () => {
    backend(openDay());
    renderApp("/app/talk");

    expect(await screen.findByText("זו השיחה הראשונה שלנו, אני כאן להקשיב לכל מה שעובר עלייך")).toBeTruthy();
    expect(screen.getByRole("button", { name: "להתחיל לדבר" })).toBeTruthy();
    expect(screen.getByText("⏳ 34 דק' השבוע")).toBeTruthy();
  });

  it("greets a returning visitor, with the returning sentence and the continue button", async () => {
    backend(openDay({}, { weeks: [{ week_id: WEEK, starts_on: "2026-12-03", minutes_used: 20, parts: 2 }] }));
    renderApp("/app/talk");

    expect(await screen.findByText("שמח שחזרת. אפשר להמשיך מאיפה שעצרנו או לדבר על משהו חדש")).toBeTruthy();
    expect(screen.getByRole("button", { name: "להמשיך לדבר" })).toBeTruthy();
  });

  it("shows the week-end card in place of the button when the week is used up", async () => {
    backend(openDay({ week_closed: true }));
    renderApp("/app/talk");

    expect(await screen.findByText("נתראה ביום חמישי 🌙")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "להתחיל לדבר" })).toBeNull();
  });

  it("opens the chat with the greeting-free state when the start button is pressed", async () => {
    const calls = backend(openDay());
    renderApp("/app/talk");

    fireEvent.click(await screen.findByRole("button", { name: "להתחיל לדבר" }));

    expect(await chatIsOpen()).toBeTruthy();
    expect(screen.getByText("מקשיב לך")).toBeTruthy();
    expect(calls.some((call) => call.method === "POST" && call.path === "/parts")).toBe(true);
  });

  it("opens an active part straight away, with this week's messages", async () => {
    backend(
      openDay(
        { active_part_id: PART },
        {
          weeks: [{ week_id: WEEK, starts_on: "2026-12-07", minutes_used: 8, parts: 1 }],
          messages: [
            { role: "user", text: "היה יום ארוך", created_at: NOW.toISOString(), citations: [] },
            { role: "assistant", text: "תודה ששיתפת", created_at: NOW.toISOString(), citations: [] },
          ],
        },
      ),
    );
    renderApp("/app/talk");

    expect(await screen.findByText("היה יום ארוך")).toBeTruthy();
    expect(screen.getByText("תודה ששיתפת")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "להתחיל לדבר" })).toBeNull();
  });
});

describe("the conversation", () => {
  it("shows the thinking state while the reply is on its way, then the reply", async () => {
    let answer!: (value: Answer) => void;
    const reply = new Promise<Answer>((resolve) => {
      answer = resolve;
    });
    backend(openDay({ active_part_id: PART }, { chat: () => reply }));
    renderApp("/app/talk");
    await chatIsOpen();

    say("הרגשתי קצת פחות לבד");

    expect(await screen.findByRole("status", { name: "Wingmate חושב" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "שליחה" }).hasAttribute("disabled")).toBe(true);

    await act(async () => {
      vi.advanceTimersByTime(6000);
    });
    expect(await screen.findByText("עוד רגע, אני חושב על זה לעומק")).toBeTruthy();

    await act(async () => {
      answer({ status: 200, json: { ...REPLY, text: "שמח לשמוע" } });
    });
    expect(await screen.findByText("שמח לשמוע")).toBeTruthy();
    expect(screen.queryByRole("status", { name: "Wingmate חושב" })).toBeNull();
  });

  it("turns a research marker into a 📖 that opens the card, and drops unknown markers", async () => {
    const memory: Citation = { id: "M1", kind: "memory", text: "שותפה לעבודה", date: "2026-12-01" };
    backend(
      openDay(
        { active_part_id: PART },
        {
          chat: () => ({
            status: 200,
            json: {
              ...REPLY,
              text: "יש מחקר גדול[R1] שמצא משהו[M1] ועוד[R9] אפשר לבדוק",
              citations: [RESEARCH, memory],
            },
          }),
        },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();

    say("אני מרגיש לבד");

    const icons = await screen.findAllByRole("button", { name: "מקור מחקר" });
    expect(icons).toHaveLength(1);
    expect(screen.queryByText(/\[R9\]|\[M1\]/)).toBeNull();

    fireEvent.click(icons[0]);
    const card = await screen.findByRole("region", { name: "מקור מחקר" });
    expect(within(card).getByRole("heading", { name: RESEARCH.title })).toBeTruthy();
    expect(within(card).getByText("ראיות גבוהות")).toBeTruthy();
    expect(within(card).getByText(RESEARCH.excerpt)).toBeTruthy();
    expect(within(card).getByRole("link", { name: /למחקר המקורי/ }).getAttribute("href")).toBe(RESEARCH.url);

    fireEvent.click(within(card).getByRole("button", { name: "סגירה" }));
    expect(screen.queryByRole("region", { name: "מקור מחקר" })).toBeNull();
  });

  it("puts the message back in the box when the reply is too slow (503)", async () => {
    backend(
      openDay(
        { active_part_id: PART },
        { chat: () => ({ status: 503, json: { error: { code: "service_unavailable", message: "", request_id: "r" } } }) },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();

    say("נשארתי ערה כל הלילה");

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText("לקח לי יותר מדי זמן לענות, אפשר לשלוח שוב")).toBeTruthy();
    expect((screen.getByRole("textbox", { name: "הודעה" }) as HTMLInputElement).value).toBe("נשארתי ערה כל הלילה");
    expect(screen.queryByText("נשארתי ערה כל הלילה")).toBeNull();
  });

  it("shows the 10-minute notice once: Premium opens the dialog, ✕ closes the notice", async () => {
    backend(
      openDay(
        { active_part_id: PART },
        {
          chat: () => ({
            status: 200,
            json: { ...REPLY, minutes_left: 9, time_notice: { text: "x", premium_link: "/premium" } },
          }),
        },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();

    say("עוד דבר אחד");

    expect(await screen.findByText(/עוד 9 דקות השבוע/)).toBeTruthy();
    expect(screen.getByText("⏳ 9 דק' השבוע").className).toContain("corner-pill--low");

    fireEvent.click(screen.getByRole("button", { name: "Premium" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Wingmate Premium ✨")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "סגירה" }));

    fireEvent.click(screen.getByRole("button", { name: "סגירה" }));
    expect(screen.queryByText(/עוד 9 דקות השבוע/)).toBeNull();
  });

  it("replaces the composer with the week-end card when the reply uses up the week", async () => {
    backend(
      openDay(
        { active_part_id: PART },
        {
          chat: () => ({
            status: 200,
            json: { ...REPLY, minutes_left: 0, week_closed: true, week_end_message: "x" },
          }),
        },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();

    say("תודה על השבוע");

    expect(await screen.findByText("איזה כיף שטוב לך כאן 💙")).toBeTruthy();
    expect(screen.getByText("נתראה ביום חמישי 🌙")).toBeTruthy();
    expect(screen.queryByRole("textbox", { name: "הודעה" })).toBeNull();
  });

  it("shows the week-end card when a message is refused because the week is used up (409)", async () => {
    // The week runs out on the server while the chat is open: the next message is refused.
    const server = openDay({ active_part_id: PART });
    server.chat = () => {
      server.budget = { ...server.budget, week_closed: true };
      return { status: 409, json: { error: { code: "conflict", message: "", request_id: "r" } } };
    };
    backend(server);
    renderApp("/app/talk");
    await chatIsOpen();

    say("עוד הודעה");

    expect(await screen.findByText("איזה כיף שטוב לך כאן 💙")).toBeTruthy();
  });
});

describe("the stop and the check-in", () => {
  const stopReply: Answer = {
    status: 200,
    json: { type: "stop", text: "x" },
  };

  it("shows the stop screen with ERAN, and the 0-10 check-in after 'I am ready'", async () => {
    backend(openDay({ active_part_id: PART }, { chat: () => stopReply }));
    renderApp("/app/talk");
    await chatIsOpen();

    say("אני לא רוצה להמשיך");

    expect(await screen.findByText("אני ממש שמח שסיפרת לי 🤍")).toBeTruthy();
    expect(screen.getByRole("link", { name: /לצ'אט עם ער"ן/ }).getAttribute("href")).toBe(
      "https://www.eran.org.il/online-emotional-help/",
    );
    expect(screen.getByRole("link", { name: "להתקשר ל-1201" }).getAttribute("href")).toBe("tel:1201");

    fireEvent.click(screen.getByRole("button", { name: "אני מוכנה לחזור" }));
    expect(screen.getByRole("group", { name: "ציון מ-0 עד 10" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /^\d+$/ })).toHaveLength(11);
  });

  it.each([
    [2, "תודה שאמרת את האמת 🤍", "לנסות שוב מאוחר יותר"],
    [5, "תודה ששיתפת 🤍", "לחזור לשיחה"],
    [9, "שמח לשמוע 🤍", "לחזור לשיחה"],
  ])("a score of %i gives its band", async (score, title, next) => {
    const calls = backend(
      openDay(
        { active_part_id: PART },
        {
          chat: () => stopReply,
          checkIn: () => ({ status: 200, json: { band: score <= 3 ? "help" : score <= 6 ? "careful" : "normal", message: null } }),
        },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();
    say("לא בטוחה שאני פה");
    fireEvent.click(await screen.findByRole("button", { name: "אני מוכנה לחזור" }));

    fireEvent.click(screen.getByRole("button", { name: String(score) }));

    expect(await screen.findByText(title)).toBeTruthy();
    expect(calls.at(-1)).toMatchObject({ method: "POST", path: "/safety/check-in", body: { part_id: PART, score } });
    expect(screen.getByRole("button", { name: next })).toBeTruthy();
  });

  it("a refused message (409, check-in required) opens the stop screen and keeps the text", async () => {
    backend(
      openDay(
        { active_part_id: PART },
        {
          chat: () => ({ status: 409, json: { error: { code: "conflict", message: "check-in required", request_id: "r" } } }),
          checkIn: () => ({ status: 200, json: { band: "normal", message: null } }),
        },
      ),
    );
    renderApp("/app/talk");
    await chatIsOpen();

    say("חוזרת לשיחה");

    expect(await screen.findByText("אני ממש שמח שסיפרת לי 🤍")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "אני מוכנה לחזור" }));
    fireEvent.click(screen.getByRole("button", { name: "8" }));
    fireEvent.click(await screen.findByRole("button", { name: "לחזור לשיחה" }));

    expect((await chatIsOpen() as HTMLInputElement).value).toBe("חוזרת לשיחה");
  });
});

describe("the pause", () => {
  it("asks first, then says goodbye and opens a new part", async () => {
    const calls = backend(openDay({ active_part_id: PART }, { pause: () => ({ status: 200, json: { id: PART, status: "paused" } }) }));
    renderApp("/app/talk");
    await chatIsOpen();

    fireEvent.click(screen.getByRole("button", { name: "⏸ לסיים לבינתיים" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("לסיים את השיחה לבינתיים?")).toBeTruthy();

    fireEvent.click(within(dialog).getByRole("button", { name: "להישאר" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.some((call) => call.path.endsWith("/pause"))).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "⏸ לסיים לבינתיים" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "לסיים" }));

    expect(await screen.findByText("נדבר בפעם הבאה 🤍")).toBeTruthy();
    expect(calls.some((call) => call.method === "POST" && call.path === `/parts/${PART}/pause`)).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "להמשיך לדבר" }));
    expect(await chatIsOpen()).toBeTruthy();
  });
});
