// Pure helpers for the chat: the citation markers in a reply, the week the history holds, and the
// day a week resets. Nothing here reads the network or the clock except where a time is passed in.

import type { Citation, WeekSummary } from "../api/types";
import { WEEKDAY_NAMES, type Key } from "../i18n/he";

/** The time zone the week runs in (the server's WEEK_TIMEZONE). */
export const WEEK_TIME_ZONE = "Asia/Jerusalem";

/** The week's talk budget in minutes: the full amount a week starts with (the server's 3000 seconds). */
export const WEEKLY_MINUTES = 50;

/**
 * A piece of a reply: plain text, or a citation marker such as R1 or M2. `start` is where the piece
 * begins in the reply, so it can serve as a stable key.
 */
export type ReplyPart =
  | { kind: "text"; value: string; start: number }
  | { kind: "cite"; id: string; start: number };

const MARKER = /\[([RM]\d+)\]/g;

/** Splits a reply at its [R1]-style markers. The marker text itself is not kept as text. */
export function splitMarkers(reply: string): ReplyPart[] {
  const parts: ReplyPart[] = [];
  let last = 0;
  for (const match of reply.matchAll(MARKER)) {
    const index = match.index ?? 0;
    if (index > last) parts.push({ kind: "text", value: reply.slice(last, index), start: last });
    parts.push({ kind: "cite", id: match[1], start: index });
    last = index + match[0].length;
  }
  if (last < reply.length) parts.push({ kind: "text", value: reply.slice(last), start: last });
  return parts;
}

/** The research citation a marker points to, or undefined: memories and unknown markers have none. */
export function researchFor(citations: readonly Citation[], id: string) {
  const found = citations.find((citation) => citation.id === id);
  return found?.kind === "research" ? found : undefined;
}

/** Today's date in the week's time zone, as YYYY-MM-DD (which sorts the same as the date). */
export function todayInWeekZone(now: Date): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: WEEK_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

/**
 * The week the moment is in: the one whose 7 days start on the given date or the 6 days before it.
 * A week row exists only once the user has been active in it, so it can be missing.
 */
export function currentWeek(weeks: readonly WeekSummary[], today: string): WeekSummary | undefined {
  const earliest = addDays(today, -6);
  return weeks.find((week) => week.starts_on >= earliest && week.starts_on <= today);
}

/** The date `days` days from a YYYY-MM-DD date (plain calendar arithmetic, no time zone). */
export function addDays(date: string, days: number): string {
  const [year, month, day] = date.split("-").map(Number);
  const moved = new Date(Date.UTC(year, month - 1, day + days));
  return moved.toISOString().slice(0, 10);
}

const SHORT_TO_INDEX: Record<string, number> = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };

/** The index (0 = Sunday) of the weekday of an instant, in the week's time zone. */
export function weekdayIndex(iso: string): number {
  const short = new Intl.DateTimeFormat("en-US", { weekday: "short", timeZone: WEEK_TIME_ZONE }).format(
    new Date(iso),
  );
  return SHORT_TO_INDEX[short];
}

/** The Hebrew name of the day a week resets on, for "נתראה ביום …". */
export function resetDayName(iso: string): string {
  return WEEKDAY_NAMES[weekdayIndex(iso)];
}

/** "דקה אחת" or "N דקות", in the words of the dictionary. */
export function minutesPhrase(t: (key: Key, values?: Record<string, string | number>) => string, minutes: number): string {
  return minutes === 1 ? t("minutesOne") : t("minutesMany", { minutes });
}
