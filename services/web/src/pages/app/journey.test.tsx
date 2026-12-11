// "המסע שלי": the trail, one week's page, and the delete of a week's conversation. Synthetic data
// only: Noa. Dates are fixed: the clock says 9 December 2026 in Israel.

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Answer, JourneyWeek } from "@/api/types";
import { markWeekDeleted, resetDeletedWeeks } from "@/lib/deletedWeeks";
import { defaultAnswer, noa, stubFetch, type Call } from "@/test/fixtures";
import { currentPath, renderApp } from "@/test/renderApp";

const CONSENT = "2026-11-16T09:00:00Z";
const W_NOW = "11111111-1111-4111-8111-111111111111";
const W_3 = "33333333-3333-4333-8333-333333333333";
const W_2 = "22222222-2222-4222-8222-222222222222";
const W_1 = "10101010-1010-4010-8010-101010101010";
const UNKNOWN = "99999999-9999-4999-8999-999999999999";

const WEEKS: JourneyWeek[] = [
  { week_id: W_NOW, starts_on: "2026-12-07", minutes_used: 12, parts: 1, feelings: [], topics: [], task: null },
  {
    week_id: W_3,
    starts_on: "2026-11-30",
    minutes_used: 41,
    parts: 2,
    feelings: [
      { id: "loneliness", label: "בדידות", group: "hard" },
      { id: "humor", label: "צחוק והומור", group: "good" },
    ],
    topics: ["החוג החדש בשכונה", "השכנה עם החתול"],
    task: { text: "ללכת לחוג קרמיקה", status: "done" },
  },
  {
    week_id: W_2,
    starts_on: "2026-11-23",
    minutes_used: 18,
    parts: 1,
    feelings: [{ id: "longing", label: "געגוע", group: "hard" }],
    topics: ["שיחה על הבית הישן"],
    task: null,
  },
  {
    week_id: W_1,
    starts_on: "2026-11-16",
    minutes_used: 9,
    parts: 1,
    feelings: [{ id: "unclear", label: "לא ברור", group: "unclear" }],
    topics: ["ההתחלה"],
    task: null,
  },
];

const MESSAGES = [
  { role: "user", text: "השבוע הלכתי לבד לחוג קרמיקה בשכונה", created_at: "2026-12-01T10:00:00Z", citations: [] },
  { role: "assistant", text: "איזה צעד אמיץ, איך היה לך שם?", created_at: "2026-12-01T10:00:20Z", citations: [] },
];

function answers(count: number): Answer[] {
  return Array.from({ length: count }, (_, index) => ({
    id: index + 1,
    question_id: index + 1,
    question_text: `שאלה ${index + 1} לדוגמה?`,
    text: "תשובה לדוגמה",
    answered_at: `2026-11-${String(18 + index).padStart(2, "0")}T10:00:00+02:00`,
  }));
}

type Overrides = {
  journey?: unknown;
  questionnaire?: unknown;
  history?: unknown;
  remove?: { status: number };
};

/** Answers the journey's calls. Anything else gets the usual account answers. */
function journeyFetch(overrides: Overrides = {}) {
  return stubFetch((call: Call) => {
    if (call.method === "GET" && call.path === "/journey") {
      return { status: 200, json: overrides.journey ?? WEEKS };
    }
    if (call.method === "GET" && call.path === "/me/progress-email") {
      return { status: 200, json: { eligible: false, weeks_with_talks: 0, weeks_needed: 4 } };
    }
    if (call.method === "GET" && call.path === "/questionnaire") {
      return { status: 200, json: overrides.questionnaire ?? { answered_count: 0, next_question: null, can_skip: false, answers: [] } };
    }
    if (call.method === "GET" && call.path.startsWith("/history/weeks/")) {
      return { status: 200, json: overrides.history ?? { messages: MESSAGES } };
    }
    if (call.method === "DELETE" && call.path.startsWith("/history/weeks/")) {
      return overrides.remove ?? { status: 204 };
    }
    return defaultAnswer(call, noa({ consent_at: CONSENT }));
  });
}

/**
 * The trail's entries, in the order they are on the page. A week (or the orb with a week) is a button,
 * named by its label; a milestone is named by its title, the text beside its decorative dot.
 */
function trailEntries(): string[] {
  return Array.from(document.querySelectorAll(".trail__node")).map((node) => {
    const button = node.querySelector("button");
    if (button !== null) return button.getAttribute("aria-label") ?? "";
    return node.querySelector(".trail__title")?.textContent ?? "";
  });
}

/** The weeks, with today's week (the orb) holding three feelings, one of each group. */
function withFeelingsOnNow(): JourneyWeek[] {
  const feelings = [
    { id: "calm", label: "שקט", group: "good" as const },
    { id: "anxious", label: "חרדה", group: "hard" as const },
    { id: "unclear", label: "לא ברור", group: "unclear" as const },
  ];
  return WEEKS.map((week) => (week.week_id === W_NOW ? { ...week, feelings } : week));
}

/** The trail's node of today's week: its button is named "את כאן" with the window's dates. */
function orbNode(): HTMLElement {
  const button = screen.getByRole("button", { name: "את כאן, 7–13 בדצמבר" });
  return button.closest(".trail__node") as HTMLElement;
}

async function openTrail() {
  renderApp("/app/journey");
  return screen.findByRole("list", { name: "המסע שלי" });
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-09T12:00:00+02:00"));
});

afterEach(() => {
  vi.useRealTimers();
  resetDeletedWeeks();
});

describe("the progress email card", () => {
  it("sits above the trail and leaves the trail's entries as they were", async () => {
    journeyFetch();
    await openTrail();
    await screen.findByText(
      "אחרי 4 שבועות של שיחות אשלח לך דוח על החוזקות שלך, השיחות והמשימות שקבענו יחד",
      undefined,
      { timeout: 3000 },
    );
    const card = document.querySelector(".progress-email") as Node;
    const trail = document.querySelector(".trail") as Node;

    expect(Boolean(card.compareDocumentPosition(trail) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
  });
});

describe("the trail", () => {
  it("shows today's week on top, then the weeks and the milestones, down to the start", async () => {
    journeyFetch();
    await openTrail();

    expect(trailEntries()).toEqual([
      "את כאן, 7–13 בדצמבר",
      "משימה קטנה הושלמה",
      "שבוע 3, 30 בנובמבר – 6 בדצמבר",
      "שבוע 2, 23–29 בנובמבר",
      "השיחה הראשונה",
      "שבוע 1, 16–22 בנובמבר",
      "ההתחלה",
    ]);
  });

  it("gives each week its feelings, colored by their group", async () => {
    journeyFetch();
    await openTrail();

    const week3 = screen.getByRole("button", { name: "שבוע 3, 30 בנובמבר – 6 בדצמבר" }).closest(".trail__node") as HTMLElement;
    expect(within(week3).getByText("בדידות").className).toContain("feeling-chip--hard");
    expect(within(week3).getByText("צחוק והומור").className).toContain("feeling-chip--good");
    const week1 = screen.getByRole("button", { name: "שבוע 1, 16–22 בנובמבר" }).closest(".trail__node") as HTMLElement;
    expect(within(week1).getByText("לא ברור").className).toContain("feeling-chip--unclear");
  });

  it("gives today's week its feelings too, on the orb, colored by their group", async () => {
    journeyFetch({ journey: withFeelingsOnNow() });
    await openTrail();

    const orb = orbNode();
    expect(within(orb).getByText("שקט").className).toContain("feeling-chip--good");
    expect(within(orb).getByText("חרדה").className).toContain("feeling-chip--hard");
    expect(within(orb).getByText("לא ברור").className).toContain("feeling-chip--unclear");
  });

  it("says the orb's week conversations were deleted in place of its feelings", async () => {
    journeyFetch({ journey: withFeelingsOnNow() });
    markWeekDeleted(W_NOW);
    await openTrail();

    const orb = orbNode();
    expect(within(orb).getByText("השיחות נמחקו")).toBeTruthy();
    expect(within(orb).queryByText("שקט")).toBeNull();
  });

  it("writes the milestones with their own words and the task's words under it", async () => {
    journeyFetch();
    await openTrail();

    expect(screen.getByText("משימה קטנה הושלמה")).toBeTruthy();
    expect(screen.getByText("🎯").getAttribute("aria-hidden")).toBe("true");
    expect(screen.getByText("ללכת לחוג קרמיקה ✓")).toBeTruthy();
    expect(screen.getByText("ההתחלה")).toBeTruthy();
    expect(screen.getByText("🌱").getAttribute("aria-hidden")).toBe("true");
    expect(screen.getByText("הצטרפת ל-Wingmate")).toBeTruthy();
  });

  it("adds the tenth-answer milestone when ten questions are answered", async () => {
    journeyFetch({ questionnaire: { answered_count: 10, next_question: null, can_skip: true, answers: answers(10) } });
    await openTrail();

    expect(screen.getByText("ענית על 10 שאלות")).toBeTruthy();
    expect(screen.getByText("📝").getAttribute("aria-hidden")).toBe("true");
  });

  it("leaves the tenth-answer milestone out with fewer answers", async () => {
    journeyFetch({ questionnaire: { answered_count: 9, next_question: null, can_skip: true, answers: answers(9) } });
    await openTrail();

    expect(screen.queryByText("ענית על 10 שאלות")).toBeNull();
  });

  it("shows the window's dates on the orb when today's week has no row yet", async () => {
    journeyFetch({ journey: WEEKS.filter((week) => week.week_id !== W_NOW) });
    await openTrail();

    expect(screen.getByText("את כאן")).toBeTruthy();
    expect(screen.getByText("השבוע · 7–13 בדצמבר")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /את כאן/ })).toBeNull();
  });

  it("shows the weeks without their details when insight-service cannot be reached", async () => {
    journeyFetch({
      journey: WEEKS.map((week) => ({ ...week, feelings: null, topics: null, task: null })),
    });
    await openTrail();

    expect(screen.getByRole("button", { name: "שבוע 3, 30 בנובמבר – 6 בדצמבר" })).toBeTruthy();
    expect(screen.queryByText("בדידות")).toBeNull();
    expect(screen.queryByText("ללכת לחוג קרמיקה ✓")).toBeNull();
  });

  it("opens a week's own page when its dot is pressed", async () => {
    journeyFetch();
    await openTrail();

    fireEvent.click(screen.getByRole("button", { name: "שבוע 2, 23–29 בנובמבר" }));

    expect(await screen.findByRole("heading", { name: "23–29 בנובמבר" })).toBeTruthy();
    expect(currentPath()).toBe(`/app/journey/weeks/${W_2}`);
  });
});

describe("a week's page", () => {
  it("shows the summary, the conversation read only, and the way to delete it", async () => {
    journeyFetch();
    renderApp(`/app/journey/weeks/${W_3}`);

    expect(await screen.findByRole("heading", { name: "30 בנובמבר – 6 בדצמבר" })).toBeTruthy();
    const summary = screen.getByRole("heading", { name: "סיכום השבוע" }).closest("section") as HTMLElement;
    // The topics are the assistant's own notes: the summary never shows them.
    expect(within(summary).queryByText("על מה דיברנו")).toBeNull();
    expect(within(summary).queryByText("החוג החדש בשכונה · השכנה עם החתול")).toBeNull();
    expect(within(summary).getByText("בדידות")).toBeTruthy();
    expect(within(summary).getByText("ללכת לחוג קרמיקה")).toBeTruthy();
    expect(within(summary).getByText("✓ עשית את זה")).toBeTruthy();
    const conversation = screen.getByRole("region", { name: "השיחות" });
    expect(within(conversation).getByText("השבוע הלכתי לבד לחוג קרמיקה בשכונה")).toBeTruthy();
    expect(within(conversation).getByText("איזה צעד אמיץ, איך היה לך שם?")).toBeTruthy();
    expect(screen.getByRole("button", { name: "🗑 למחוק את השיחות של השבוע" })).toBeTruthy();
  });

  it("says a week with no summary yet has none, and a week with no conversation has none", async () => {
    journeyFetch({ history: { messages: [] } });
    renderApp(`/app/journey/weeks/${W_NOW}`);

    expect(await screen.findByText("הסיכום ייכתב כשהשבוע ייסגר")).toBeTruthy();
    expect(screen.getByText("אין שיחות בשבוע הזה")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "🗑 למחוק את השיחות של השבוע" })).toBeNull();
  });

  it("says when insight-service cannot be reached instead of showing an empty summary", async () => {
    journeyFetch({ journey: WEEKS.map((week) => ({ ...week, feelings: null, topics: null, task: null })) });
    renderApp(`/app/journey/weeks/${W_3}`);

    expect(await screen.findByText("השירות לא זמין כרגע, נסו שוב בעוד רגע")).toBeTruthy();
    expect(screen.queryByText("על מה דיברנו")).toBeNull();
  });

  it("says a week the user does not have cannot be found", async () => {
    journeyFetch();
    renderApp(`/app/journey/weeks/${UNKNOWN}`);

    expect(await screen.findByText("השבוע הזה לא נמצא")).toBeTruthy();
  });

  it("the question about deleting says what goes, and what stays", async () => {
    journeyFetch();
    renderApp(`/app/journey/weeks/${W_3}`);
    fireEvent.click(await screen.findByRole("button", { name: "🗑 למחוק את השיחות של השבוע" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "למחוק את השיחות של 30 בנובמבר – 6 בדצמבר?" })).toBeTruthy();
    expect(dialog.textContent).toContain("כל ההודעות של השבוע יימחקו לתמיד, ואי אפשר להחזיר אותן");
    // Noa's address is the feminine form, so the text says עלייך.
    expect(dialog.textContent).toContain('מה שלמדתי עלייך נשאר ב"מה Wingmate יודע עליי", ואפשר למחוק גם שם');
  });

  it("keeping the conversation closes the question and deletes nothing", async () => {
    const calls = journeyFetch();
    renderApp(`/app/journey/weeks/${W_3}`);
    fireEvent.click(await screen.findByRole("button", { name: "🗑 למחוק את השיחות של השבוע" }));
    const dialog = await screen.findByRole("dialog");

    fireEvent.click(within(dialog).getByRole("button", { name: "להשאיר" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.filter((call) => call.method === "DELETE")).toEqual([]);
  });

  it("deleting removes the conversation and the summary, and the trail says so", async () => {
    const calls = journeyFetch();
    renderApp(`/app/journey/weeks/${W_3}`);
    fireEvent.click(await screen.findByRole("button", { name: "🗑 למחוק את השיחות של השבוע" }));
    const dialog = await screen.findByRole("dialog");

    fireEvent.click(within(dialog).getByRole("button", { name: "למחוק את השיחות" }));

    expect(await screen.findByText("השיחות של השבוע הזה נמחקו")).toBeTruthy();
    expect(screen.queryByText("על מה דיברנו")).toBeNull();
    expect(screen.queryByText("השבוע הלכתי לבד לחוג קרמיקה בשכונה")).toBeNull();
    expect(calls.find((call) => call.method === "DELETE")?.path).toBe(`/history/weeks/${W_3}`);

    fireEvent.click(screen.getByRole("button", { name: "→ חזרה למסלול" }));
    const node = (await screen.findByRole("button", { name: "שבוע 3, 30 בנובמבר – 6 בדצמבר" })).closest(".trail__node");
    expect(within(node as HTMLElement).getByText("השיחות נמחקו")).toBeTruthy();
    expect(within(node as HTMLElement).queryByText("בדידות")).toBeNull();
  });

  it("when the delete fails, nothing is removed and the question says what happened", async () => {
    journeyFetch({ remove: { status: 503 } });
    renderApp(`/app/journey/weeks/${W_3}`);
    fireEvent.click(await screen.findByRole("button", { name: "🗑 למחוק את השיחות של השבוע" }));
    const dialog = await screen.findByRole("dialog");

    fireEvent.click(within(dialog).getByRole("button", { name: "למחוק את השיחות" }));

    expect(await within(dialog).findByRole("alert")).toBeTruthy();
    expect(within(dialog).getByRole("alert").textContent).toBe("השירות לא זמין כרגע, נסו שוב בעוד רגע");
    expect(screen.getByRole("heading", { name: "סיכום השבוע" })).toBeTruthy();
    expect(screen.queryByText("השיחות של השבוע הזה נמחקו")).toBeNull();
  });

  it("returns to the trail with the back button", async () => {
    journeyFetch();
    renderApp(`/app/journey/weeks/${W_3}`);
    fireEvent.click(await screen.findByRole("button", { name: "→ חזרה למסלול" }));

    expect(await screen.findByRole("list", { name: "המסע שלי" })).toBeTruthy();
    expect(currentPath()).toBe("/app/journey");
  });
});

describe("the journey's lead", () => {
  it("is the approved sentence above the trail", async () => {
    journeyFetch();
    await act(async () => {
      renderApp("/app/journey");
    });

    expect(await screen.findByText("כל נקודה בשביל היא שבוע שעברת, וכל דגל הוא צעד שעשית")).toBeTruthy();
  });
});
