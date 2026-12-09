// One week of the journey: its summary (from GET /journey) and its conversation (from the history).
// "missing" is a week the user does not have (or no longer has).

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { errorKey } from "@/api/errors";
import type { HistoryMessage, JourneyWeek } from "@/api/types";
import type { Key } from "@/i18n/he";
import { currentWeek, todayInWeekZone } from "@/lib/chat";

export type WeekData =
  | { status: "loading" }
  | { status: "missing" }
  | { status: "error"; problem: Key }
  | { status: "ready"; week: JourneyWeek; isCurrent: boolean; messages: HistoryMessage[] };

export function useWeekData(weekId: string): WeekData {
  const [data, setData] = useState<WeekData>({ status: "loading" });

  useEffect(() => {
    let active = true;
    Promise.all([api.journey(), api.historyWeek(weekId)])
      .then(([weeks, conversation]) => {
        if (!active) return;
        const week = weeks.find((item) => item.week_id === weekId);
        if (week === undefined) {
          setData({ status: "missing" });
          return;
        }
        const isCurrent = currentWeek(weeks, todayInWeekZone(new Date()))?.week_id === weekId;
        setData({ status: "ready", week, isCurrent, messages: conversation.messages });
      })
      .catch((error: unknown) => {
        if (!active) return;
        const missing = error instanceof ApiError && error.status === 404;
        setData(missing ? { status: "missing" } : { status: "error", problem: errorKey(error, "other") });
      });
    return () => {
      active = false;
    };
  }, [weekId]);

  return data;
}
