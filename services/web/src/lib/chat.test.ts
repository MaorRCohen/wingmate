import { describe, expect, it } from "vitest";

import type { Citation, WeekSummary } from "@/api/types";

import { addDays, currentWeek, researchFor, splitMarkers, todayInWeekZone, weekdayIndex } from "./chat";

describe("splitMarkers", () => {
  it("keeps the text around a marker and reports the marker's id and place", () => {
    // "יש מחקר" is 7 characters, and the marker "[R1]" is 4.
    expect(splitMarkers("יש מחקר[R1] אפשר לבדוק")).toEqual([
      { kind: "text", value: "יש מחקר", start: 0 },
      { kind: "cite", id: "R1", start: 7 },
      { kind: "text", value: " אפשר לבדוק", start: 11 },
    ]);
  });

  it("returns the whole text when there is no marker", () => {
    expect(splitMarkers("בלי מקורות")).toEqual([{ kind: "text", value: "בלי מקורות", start: 0 }]);
  });

  it("handles markers at the start and the end, and two in a row", () => {
    expect(splitMarkers("[M1][R2]")).toEqual([
      { kind: "cite", id: "M1", start: 0 },
      { kind: "cite", id: "R2", start: 4 },
    ]);
  });
});

const research: Citation = {
  id: "R1",
  kind: "research",
  title: "כותרת",
  url: "https://doi.org/10.0000/example",
  evidence_level: "high",
  excerpt: "תקציר",
};
const memory: Citation = { id: "M1", kind: "memory", text: "זיכרון", date: "2026-12-01" };

describe("researchFor", () => {
  it("finds a research card by its id", () => {
    expect(researchFor([memory, research], "R1")).toBe(research);
  });

  it("has no card for a memory, or for an id that was not cited", () => {
    expect(researchFor([memory, research], "M1")).toBeUndefined();
    expect(researchFor([research], "R9")).toBeUndefined();
  });
});

const weeks: WeekSummary[] = [
  { week_id: "a", starts_on: "2026-11-29", minutes_used: 50, parts: 2 },
  { week_id: "b", starts_on: "2026-12-06", minutes_used: 12, parts: 1 },
];

describe("currentWeek", () => {
  it("is the week whose 7 days include today", () => {
    expect(currentWeek(weeks, "2026-12-09")?.week_id).toBe("b");
    expect(currentWeek(weeks, "2026-12-06")?.week_id).toBe("b");
  });

  it("is missing when the newest row is older than 7 days", () => {
    expect(currentWeek(weeks, "2026-12-14")).toBeUndefined();
  });

  it("is missing when the week has no row yet, even though an older week does", () => {
    expect(currentWeek([weeks[0]], "2026-12-09")).toBeUndefined();
  });
});

describe("dates", () => {
  it("adds calendar days across a month end", () => {
    expect(addDays("2026-12-30", 3)).toBe("2027-01-02");
    expect(addDays("2026-12-09", -6)).toBe("2026-12-03");
  });

  it("gives today's date in the week's zone", () => {
    // 22:30 UTC on the 9th is already the 10th in Jerusalem (UTC+2 in winter).
    expect(todayInWeekZone(new Date("2026-12-09T22:30:00Z"))).toBe("2026-12-10");
  });

  it("names the weekday of a reset moment in the week's zone", () => {
    // 2026-12-10 is a Thursday.
    expect(weekdayIndex("2026-12-10T00:00:00+02:00")).toBe(4);
    // 23:30 UTC on Wednesday is Thursday morning in Jerusalem.
    expect(weekdayIndex("2026-12-09T23:30:00Z")).toBe(4);
  });
});
