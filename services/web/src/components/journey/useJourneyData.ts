// The journey's data: the weeks (GET /journey) and the questionnaire's answers, for the 10th-answer
// milestone. The answers are optional: when the questionnaire cannot be reached, the page goes on
// without that milestone.

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { Answer, JourneyWeek } from "@/api/types";
import type { Key } from "@/i18n/he";

export type JourneyData =
  | { status: "loading" }
  | { status: "error"; problem: Key }
  | { status: "ready"; weeks: JourneyWeek[]; answers: Answer[] };

async function answersOrNone(): Promise<Answer[]> {
  try {
    return (await api.questionnaire()).answers;
  } catch {
    return [];
  }
}

export function useJourneyData(): JourneyData {
  const [data, setData] = useState<JourneyData>({ status: "loading" });

  useEffect(() => {
    let active = true;
    Promise.all([api.journey(), answersOrNone()])
      .then(([weeks, answers]) => {
        if (active) setData({ status: "ready", weeks, answers });
      })
      .catch((error: unknown) => {
        if (active) setData({ status: "error", problem: errorKey(error, "other") });
      });
    return () => {
      active = false;
    };
  }, []);

  return data;
}
