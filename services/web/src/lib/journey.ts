// The journey's trail: the current week at the top (the orb), then every other week and the
// milestones, newest first, and the start of the account at the very bottom.
// A week is dated by its first day, a milestone by its own day. On the same day a milestone sits
// above the week. Dates are YYYY-MM-DD in the week's time zone, so they compare as text.

import type { Answer, JourneyWeek } from "@/api/types";
import { MONTH_NAMES } from "@/i18n/he";

import { addDays, todayInWeekZone } from "./chat";

const WEEK_DAYS = 7;
const TEN_QUESTIONS = 10;
const MILESTONE_RANK = 0;
const WEEK_RANK = 1;

export type MilestoneKind = "start" | "firstTalk" | "tenAnswers" | "task";

export type Milestone = {
  kind: MilestoneKind;
  date: string;
  /** The task's own words, for the task milestone. */
  task?: string;
};

export type TrailWeek = {
  week: JourneyWeek;
  /** The week's number: the first week is 1. */
  number: number;
  /** The week's dates in Hebrew, such as "23–29 בנובמבר". */
  range: string;
  /** True when its conversation was deleted during this visit. */
  deleted: boolean;
};

export type TrailEntry = { kind: "week"; week: TrailWeek } | { kind: "milestone"; milestone: Milestone };

export type Trail = {
  /**
   * The orb: the week that holds today, when it has a week row; its dates when there is a window.
   * `deleted` is true when that week's conversation was deleted during this visit.
   */
  now: { week: JourneyWeek | null; range: string | null; deleted: boolean };
  /** Every entry below the orb, newest first. The start is the last one. */
  entries: TrailEntry[];
};

export type TrailInput = {
  weeks: readonly JourneyWeek[];
  consentAt: string;
  answers: readonly Answer[];
  today: string;
  deleted: ReadonlySet<string>;
};

/** The day (YYYY-MM-DD) of an instant, in the week's time zone. */
export function dayOf(instant: string): string {
  return todayInWeekZone(new Date(instant));
}

/** A week's dates in Hebrew: "23–29 בנובמבר", or "30 בנובמבר – 6 בדצמבר" across two months. */
export function weekRange(start: string): string {
  const [, startMonth, startDay] = dateParts(start);
  const [, endMonth, endDay] = dateParts(addDays(start, WEEK_DAYS - 1));
  if (startMonth === endMonth) return `${startDay}–${endDay} ב${MONTH_NAMES[endMonth - 1]}`;
  return `${startDay} ב${MONTH_NAMES[startMonth - 1]} – ${endDay} ב${MONTH_NAMES[endMonth - 1]}`;
}

function dateParts(iso: string): [number, number, number] {
  const [year, month, day] = iso.split("-").map(Number);
  return [year, month, day];
}

/**
 * The first day of the window that holds today. The weeks reset on one weekday, so the windows are
 * 7 days apart from the newest week. Null when there are no weeks, or the window starts after today.
 */
export function currentWindowStart(starts: readonly string[], today: string): string | null {
  const newest = starts.reduce<string | null>((latest, day) => (latest === null || day > latest ? day : latest), null);
  if (newest === null) return null;
  let start = newest;
  while (addDays(start, WEEK_DAYS) <= today) start = addDays(start, WEEK_DAYS);
  return start <= today ? start : null;
}

/** The milestones the data shows: the first talk, the tenth answer, and each task done. */
function milestonesOf(weeks: readonly JourneyWeek[], answers: readonly Answer[]): Milestone[] {
  const found: Milestone[] = [];
  const firstTalk = weeks.find((week) => week.parts > 0);
  if (firstTalk !== undefined) found.push({ kind: "firstTalk", date: firstTalk.starts_on });

  const oldestFirst = [...answers].sort((a, b) => Date.parse(a.answered_at) - Date.parse(b.answered_at));
  if (oldestFirst.length >= TEN_QUESTIONS) {
    found.push({ kind: "tenAnswers", date: dayOf(oldestFirst[TEN_QUESTIONS - 1].answered_at) });
  }

  for (const week of weeks) {
    if (week.task?.status === "done") {
      // The task is done during its week; the last day of the week stands for it.
      found.push({ kind: "task", date: addDays(week.starts_on, WEEK_DAYS - 1), task: week.task.text });
    }
  }
  return found;
}

/** The trail for the journey page. Pure: the page passes today and the deleted weeks in. */
export function buildTrail(input: TrailInput): Trail {
  const weeks = [...input.weeks].sort((a, b) => a.starts_on.localeCompare(b.starts_on));
  const numbers = new Map(weeks.map((week, index) => [week.week_id, index + 1]));
  const windowStart = currentWindowStart(
    weeks.map((week) => week.starts_on),
    input.today,
  );
  const current = weeks.find((week) => week.starts_on === windowStart);

  const dated: { date: string; rank: number; entry: TrailEntry }[] = [];
  for (const week of weeks) {
    if (week === current) continue;
    const trailWeek: TrailWeek = {
      week,
      number: numbers.get(week.week_id) ?? 0,
      range: weekRange(week.starts_on),
      deleted: input.deleted.has(week.week_id),
    };
    dated.push({ date: week.starts_on, rank: WEEK_RANK, entry: { kind: "week", week: trailWeek } });
  }
  for (const milestone of milestonesOf(weeks, input.answers)) {
    dated.push({ date: milestone.date, rank: MILESTONE_RANK, entry: { kind: "milestone", milestone } });
  }
  dated.sort((a, b) => b.date.localeCompare(a.date) || a.rank - b.rank);

  const start: TrailEntry = { kind: "milestone", milestone: { kind: "start", date: dayOf(input.consentAt) } };
  const nowDeleted = current !== undefined && input.deleted.has(current.week_id);
  return {
    now: {
      week: current ?? null,
      range: windowStart === null ? null : weekRange(windowStart),
      deleted: nowDeleted,
    },
    entries: [...dated.map((item) => item.entry), start],
  };
}
