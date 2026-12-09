// The trail's model: which week is on top, where each milestone falls, and what each entry says.
// Synthetic data only: the persona is Noa.

import { describe, expect, it } from "vitest";

import type { Answer, JourneyWeek } from "@/api/types";

import { buildTrail, currentWindowStart, dayOf, weekRange, type TrailEntry } from "./journey";

const TODAY = "2026-12-09";
const NONE = new Set<string>();

function week(id: string, starts_on: string, overrides: Partial<JourneyWeek> = {}): JourneyWeek {
  return {
    week_id: id,
    starts_on,
    minutes_used: 10,
    parts: 0,
    feelings: [],
    topics: [],
    task: null,
    ...overrides,
  };
}

function answer(order: number, answered_at: string): Answer {
  return {
    id: order,
    question_id: order,
    question_text: `שאלה ${order} לדוגמה?`,
    text: "תשובה לדוגמה",
    answered_at,
  };
}

/** Labels of the entries, for a short assertion: a week by its id, a milestone by its kind. */
function labels(entries: TrailEntry[]): string[] {
  return entries.map((entry) =>
    entry.kind === "week" ? entry.week.week.week_id : entry.milestone.kind,
  );
}

describe("the dates", () => {
  it("writes a week's dates in Hebrew, with the month after each day", () => {
    expect(weekRange("2026-11-23")).toBe("23–29 בנובמבר");
    expect(weekRange("2026-11-30")).toBe("30 בנובמבר – 6 בדצמבר");
  });

  it("gives the day of an instant in the week's time zone", () => {
    // 23:30 UTC on the 8th is already the 9th in Israel.
    expect(dayOf("2026-12-08T23:30:00Z")).toBe("2026-12-09");
  });
});

describe("the window that holds today", () => {
  it("is 7 days apart from the newest week, so it can have no week row", () => {
    expect(currentWindowStart(["2026-11-16", "2026-11-23", "2026-11-30"], TODAY)).toBe("2026-12-07");
  });

  it("is null with no weeks at all", () => {
    expect(currentWindowStart([], TODAY)).toBeNull();
  });
});

describe("the trail", () => {
  it("puts the current week on the orb and the other weeks below it, newest first", () => {
    const trail = buildTrail({
      weeks: [
        week("w1", "2026-11-16"),
        week("w3", "2026-11-30"),
        week("w2", "2026-11-23"),
        week("now", "2026-12-07"),
      ],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: NONE,
    });

    expect(trail.now.week?.week_id).toBe("now");
    expect(trail.now.range).toBe("7–13 בדצמבר");
    expect(labels(trail.entries)).toEqual(["w3", "w2", "w1", "start"]);
  });

  it("marks the orb's week as deleted when its conversation was deleted", () => {
    const trail = buildTrail({
      weeks: [week("now", "2026-12-07")],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: new Set(["now"]),
    });

    expect(trail.now.week?.week_id).toBe("now");
    expect(trail.now.deleted).toBe(true);
  });

  it("numbers the weeks from the first, and marks a deleted week", () => {
    const trail = buildTrail({
      weeks: [week("w1", "2026-11-16"), week("w2", "2026-11-23")],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: new Set(["w1"]),
    });
    const weeksShown = trail.entries.flatMap((entry) => (entry.kind === "week" ? [entry.week] : []));

    expect(weeksShown.map((item) => [item.number, item.deleted])).toEqual([
      [2, false],
      [1, true],
    ]);
  });

  it("has no orb week when no week row holds today, but still shows the window's dates", () => {
    const trail = buildTrail({
      weeks: [week("w2", "2026-11-23")],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: NONE,
    });

    expect(trail.now.week).toBeNull();
    expect(trail.now.range).toBe("7–13 בדצמבר");
    expect(labels(trail.entries)).toEqual(["w2", "start"]);
  });

  it("is only the start when there are no weeks and no answers", () => {
    const trail = buildTrail({
      weeks: [],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: NONE,
    });

    expect(trail.now).toEqual({ week: null, range: null, deleted: false });
    expect(labels(trail.entries)).toEqual(["start"]);
  });

  it("puts the first talk on the first week with parts, just above that week", () => {
    const trail = buildTrail({
      weeks: [week("w1", "2026-11-16", { parts: 0 }), week("w2", "2026-11-23", { parts: 2 })],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: NONE,
    });

    // The first talk sits just above the week it happened in, which is then followed by the older week.
    expect(labels(trail.entries)).toEqual(["firstTalk", "w2", "w1", "start"]);
  });

  it("places the milestones by their dates: a tenth answer, and a task done in its week", () => {
    // Ten answers on the 18th to the 27th: the tenth is on the 27th.
    const tenAnswers = Array.from({ length: 10 }, (_, index) =>
      answer(index + 1, `2026-11-${String(18 + index).padStart(2, "0")}T10:00:00+02:00`),
    );
    const trail = buildTrail({
      weeks: [
        week("w2", "2026-11-23", { task: { text: "ללכת לחוג", status: "done" } }),
        week("w1", "2026-11-16"),
      ],
      consentAt: "2026-11-16T09:00:00Z",
      answers: tenAnswers,
      today: TODAY,
      deleted: NONE,
    });

    // The task is dated by the last day of its week (29 Nov), the tenth answer by its day (27 Nov).
    expect(labels(trail.entries)).toEqual(["task", "tenAnswers", "w2", "w1", "start"]);
    const task = trail.entries.find((entry) => entry.kind === "milestone" && entry.milestone.kind === "task");
    expect(task?.kind === "milestone" && task.milestone.task).toBe("ללכת לחוג");
  });

  it("leaves out the tenth-answer milestone while there are fewer than ten answers", () => {
    const trail = buildTrail({
      weeks: [week("w1", "2026-11-16")],
      consentAt: "2026-11-16T09:00:00Z",
      answers: Array.from({ length: 9 }, (_, index) => answer(index + 1, "2026-11-20T10:00:00Z")),
      today: TODAY,
      deleted: NONE,
    });

    expect(labels(trail.entries)).not.toContain("tenAnswers");
  });

  it("keeps the start at the very bottom, even on the day the first week starts", () => {
    const trail = buildTrail({
      weeks: [week("w1", "2026-11-16", { parts: 1 })],
      consentAt: "2026-11-16T09:00:00Z",
      answers: [],
      today: TODAY,
      deleted: NONE,
    });

    expect(labels(trail.entries).at(-1)).toBe("start");
    expect(labels(trail.entries)).toEqual(["firstTalk", "w1", "start"]);
  });
});
