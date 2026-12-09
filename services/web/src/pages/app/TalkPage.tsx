// The talk tab. Three screens in one place:
//   start  the greeting, a first-time or a returning sentence, and the button that starts a part
//          (or the week-end card when the week's minutes are used up);
//   chat   the conversation, when a part is open (GET /budget says so; the week's messages load);
//   bye    the goodbye after a pause, with the button that opens a new part.
// The minutes are a corner pill, never a big line; the reset day comes from the budget.

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { errorKey } from "@/api/errors";
import type { Budget, HistoryMessage, WeekSummary } from "@/api/types";
import { ChatScreen } from "@/components/chat/ChatScreen";
import { MinutesPill } from "@/components/chat/MinutesPill";
import { WeekEndCard } from "@/components/chat/WeekEndCard";
import { Orb } from "@/components/Orb";
import { PremiumDialog } from "@/components/PremiumDialog";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { currentWeek, minutesPhrase, resetDayName, todayInWeekZone } from "@/lib/chat";
import { useSession } from "@/session/context";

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
  | { name: "bye"; minutes: number };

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

/** Where the tab starts: the open chat when a part is active, otherwise the start screen. */
async function loadView(): Promise<View> {
  const [budget, weeks] = await Promise.all([api.budget(), api.historyWeeks()]);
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

export function TalkPage() {
  const t = useT();
  const { me } = useSession();
  const [greeting] = useState(() => greetingFor(new Date().getHours()));
  const [view, setView] = useState<View>({ name: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<Key | null>(null);
  const [premiumOpen, setPremiumOpen] = useState(false);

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
      const part = await api.startPart();
      setView(await chatFor(part.id));
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        // The week's minutes are used up: the week-end card replaces the button.
        const start = await loadView();
        setView(start.name === "start" ? { ...start, weekClosed: true } : start);
      } else {
        setStartError(errorKey(error, "other"));
      }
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

  if (view.name === "bye") {
    return (
      <section className="talk-bye">
        <Orb size={110} />
        <h2 className="talk-bye__title">{t("byeTitle")}</h2>
        <p className="talk-bye__body">{t("byeText", { minutes: minutesPhrase(t, view.minutes) })}</p>
        <button type="button" className="cta" disabled={starting} onClick={begin}>
          {t("continueCta")}
        </button>
      </section>
    );
  }

  if (view.name === "start") {
    return (
      <section className="talk-start">
        <div className="talk-corners">
          <MinutesPill minutes={view.minutes} />
        </div>
        <div className="talk-start__top">
          <h1 className="title" style={{ fontSize: 35 }}>
            {greetingLine}
          </h1>
          {view.weekClosed ? null : (
            <p className="talk-start__body">
              {t(view.firstTime ? "talkFirstBody" : "talkReturnBody")}
            </p>
          )}
        </div>
        <div className="grow-column">
          <Orb className="talk-start__orb" />
        </div>
        {view.weekClosed ? (
          <WeekEndCard resetDay={resetDayName(view.resetAt)} onPremium={() => setPremiumOpen(true)} />
        ) : (
          <button type="button" className="cta" disabled={starting} onClick={begin}>
            {t(view.firstTime ? "talkCta" : "continueCta")}
          </button>
        )}
        {startError !== null ? (
          <p role="alert" className="talk-notice">
            {t(startError)}
          </p>
        ) : null}
        {premiumOpen ? <PremiumDialog onClose={() => setPremiumOpen(false)} /> : null}
      </section>
    );
  }

  // Loading and failed: the greeting stays, and the failure says so with a try again.
  return (
    <section className="talk-start" aria-busy={view.name === "loading"}>
      <div className="talk-start__top">
        <h1 className="title" style={{ fontSize: 35 }}>
          {greetingLine}
        </h1>
      </div>
      <div className="grow-column">
        <Orb className="talk-start__orb" />
      </div>
      {view.name === "error" ? (
        <>
          <p role="alert" className="talk-notice">
            {t("errorGeneric")}
          </p>
          <button type="button" className="cta" onClick={reload}>
            {t("retry")}
          </button>
        </>
      ) : null}
    </section>
  );
}
