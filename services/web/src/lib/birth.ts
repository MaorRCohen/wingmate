// The birth date wheels' arithmetic: the years on offer, the days in a month and the date that goes
// to the API (YYYY-MM-DD). Pure functions, so the wheels and their tests use the same rules.

import { MINIMUM_AGE } from "./age";

/** The oldest birth year on offer. The newest is the current year minus 18. */
export const FIRST_BIRTH_YEAR = 1920;

/** The years on offer, newest first: the current year minus 18 down to 1920. */
export function birthYears(today: Date): number[] {
  const years: number[] = [];
  for (let year = today.getFullYear() - MINIMUM_AGE; year >= FIRST_BIRTH_YEAR; year -= 1) {
    years.push(year);
  }
  return years;
}

export function isLeapYear(year: number): boolean {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

/**
 * The days in a month (1 to 12). With no month chosen the day list is the full 31. With no year
 * chosen, February keeps 29 days, since the leap year is not known yet.
 */
export function daysInMonth(month: number | null, year: number | null): number {
  if (month === null) return 31;
  if (month === 2) return year !== null && !isLeapYear(year) ? 28 : 29;
  return [4, 6, 9, 11].includes(month) ? 30 : 31;
}

/** The date as the API takes it: YYYY-MM-DD. */
export function toIsoDate(year: number, month: number, day: number): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${year}-${pad(month)}-${pad(day)}`;
}

/** The three parts of a date from YYYY-MM-DD, or three nulls when the text is not one. */
export function partsFromIso(
  iso: string,
): { day: number | null; month: number | null; year: number | null } {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (match === null) return { day: null, month: null, year: null };
  const [year, month, day] = match.slice(1).map(Number);
  return { day, month, year };
}
