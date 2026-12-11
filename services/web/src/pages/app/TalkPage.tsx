// The talk tab. Three screens in one place:
//   start  the greeting, a first-time or a returning sentence, and the button that starts a part
//          (or the week-end card when the week's minutes are used up);
//   chat   the conversation, when a part is open (GET /budget says so; the week's messages load);
//   bye    the goodbye after a pause, with the button that opens a new part;
//   stop   a part in crisis (GET /budget says so, also after a refresh): the stop screen, until the
//          check-in clears it, before anything else.
// The reset day comes from the budget.

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { errorKey } from "@/api/errors";
import type { Budget, HistoryMessage, WeekSummary } from "@/api/types";
import { ChatScreen } from "@/components/chat/ChatScreen";
import { StopScreen } from "@/components/chat/StopScreen";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { currentWeek, todayInWeekZone } from "@/lib/chat";
import { useSession } from "@/session/context";

import { TalkBye, TalkStart, TalkStatus } from "./TalkStart";

type View =
  | { name: "loading" }
  | { name: "error" }
  | {
      name: "start";
      minutes: number;
      resetAt: string;
      firstTime: boolean;
      weekClosed: boolean;
    }
  | { name: "chat"; partId: string; budget: Budget; history: HistoryMessage[] }
  | { name: "bye"; minutes: number }
  | { name: "stop"; partId: string };

/** The clock's time of day, greeting by hour (the phone's own clock, which is Israel time). */
function greetingFor(hour: number): Key {
  if (hour >= 5 && hour < 11) return "greetingMorning";
  if (hour >= 11 && hour < 17) return "greetingNoon";
  if (hour >= 17 && hour < 21) return "greetingEvening";
  return "greetingNight";
}

/** The messages of this week, read from the history. None until the week has a row (its first message). */
async function thisWeekMessages(weeks: WeekSummary[]): Promise<HistoryMessage[]> {
  const week = currentWeek(weeks, todayInWeekZone(new Date()));
  if (week === undefined) return [];
  return (await api.historyWeek(week.week_id)).messages;
}

/** The chat for an open part: its budget, and this week's messages. */
async function chatFor(partId: string): Promise<View> {
  const [budget, weeks] = await Promise.all([api.budget(), api.historyWeeks()]);
  return { name: "chat", partId, budget, history: await thisWeekMessages(weeks) };
}

/**
 * Where the tab starts: the stop screen when a part is in crisis (before anything else, the week's
 * end included), the open chat when a part is active, otherwise the start screen.
 */
async function loadView(): Promise<View> {
  const [budget, weeks] = await Promise.all([api.budget(), api.historyWeeks()]);
  if (budget.in_crisis && budget.crisis_part_id !== null) {
    return { name: "stop", partId: budget.crisis_part_id };
  }
  if (budget.active_part_id !== null && !budget.week_closed) {
    return {
      name: "chat",
      partId: budget.active_part_id,
      budget,
      history: await thisWeekMessages(weeks),
    };
  }
  return {
    name: "start",
    minutes: budget.minutes_left,
    resetAt: budget.next_reset_at,
    firstTime: weeks.length === 0,
    weekClosed: budget.week_closed,
  };
}

/**
 * Starts a part and opens its chat. A refused start (409: the week's minutes are used up) becomes
 * the start screen with the week-end card, so the button is not offered again.
 */
async function openNewPart(): Promise<View> {
  try {
    const part = await api.startPart();
    return await chatFor(part.id);
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      const start = await loadView();
      return start.name === "start" ? { ...start, weekClosed: true } : start;
    }
    throw error;
  }
}

export function TalkPage() {
  const t = useT();
  const { me } = useSession();
  const [greeting] = useState(() => greetingFor(new Date().getHours()));
  const [view, setView] = useState<View>({ name: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<Key | null>(null);

  useEffect(() => {
    let active = true;
    loadView().then(
      (next) => {
        if (active) setView(next);
      },
      () => {
        if (active) setView({ name: "error" });
      },
    );
    return () => {
      active = false;
    };
  }, [attempt]);

  const name = me?.display_name;
  const addressed = name ? `, ${name}` : "";
  const greetingLine = `${t(greeting)}${addressed} 🤍`;

  function reload() {
    setView({ name: "loading" });
    setAttempt((count) => count + 1);
  }

  async function begin() {
    setStarting(true);
    setStartError(null);
    try {
      setView(await openNewPart());
    } catch (error) {
      setStartError(errorKey(error, "other"));
    } finally {
      setStarting(false);
    }
  }

  if (view.name === "chat") {
    return (
      <ChatScreen
        key={view.partId}
        partId={view.partId}
        history={view.history}
        minutes={view.budget.minutes_left}
        budget={view.budget}
        onPaused={(minutes) => setView({ name: "bye", minutes })}
        onEnded={reload}
      />
    );
  }
  if (view.name === "stop") {
    // Once the check-in clears the crisis, reloading the tab goes on as it does today: the chat, or the
    // week-end card when the week is used up.
    return (
      <section className="talk-chat">
        <StopScreen partId={view.partId} onBack={reload} onEnded={reload} />
      </section>
    );
  }
  if (view.name === "bye") {
    return (
      <TalkBye minutes={view.minutes} starting={starting} startError={startError} onBegin={begin} />
    );
  }
  if (view.name === "start") {
    return (
      <TalkStart
        greetingLine={greetingLine}
        minutes={view.minutes}
        resetAt={view.resetAt}
        firstTime={view.firstTime}
        weekClosed={view.weekClosed}
        starting={starting}
        startError={startError}
        onBegin={begin}
      />
    );
  }
  return <TalkStatus greetingLine={greetingLine} failed={view.name === "error"} onRetry={reload} />;
}
