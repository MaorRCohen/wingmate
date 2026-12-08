import { describe, expect, it } from "vitest";

import { birthYears, daysInMonth, isLeapYear, partsFromIso, toIsoDate } from "./birth";

describe("the years on offer", () => {
  it("run from the current year minus 18, newest first, down to 1920", () => {
    const years = birthYears(new Date(2026, 11, 8));

    expect(years[0]).toBe(2008);
    expect(years.at(-1)).toBe(1920);
    expect(years).toHaveLength(2008 - 1920 + 1);
  });
});

describe("the days in a month", () => {
  it.each<[number, number, number]>([
    [2, 2000, 29],
    [2, 1900, 28],
    [2, 2024, 29],
    [2, 2025, 28],
    [4, 2025, 30],
    [12, 2025, 31],
  ])("month %i of %i has %i days", (month, year, days) => {
    expect(daysInMonth(month, year)).toBe(days);
  });

  it("keeps 29 days in February while the year is not chosen, and 31 with no month", () => {
    expect(daysInMonth(2, null)).toBe(29);
    expect(daysInMonth(null, 2025)).toBe(31);
  });

  it("knows the leap years by the Gregorian rule", () => {
    expect([1900, 2000, 2024, 2100].map(isLeapYear)).toEqual([false, true, true, false]);
  });
});

describe("the date that goes to the API", () => {
  it("is YYYY-MM-DD with the month and day padded", () => {
    expect(toIsoDate(1995, 6, 4)).toBe("1995-06-04");
  });

  it("reads YYYY-MM-DD back into its parts, and nothing else", () => {
    expect(partsFromIso("1995-06-14")).toEqual({ day: 14, month: 6, year: 1995 });
    expect(partsFromIso("")).toEqual({ day: null, month: null, year: null });
  });
});
