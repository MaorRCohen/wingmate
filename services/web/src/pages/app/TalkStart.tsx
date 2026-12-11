// The talk tab's screens that are not the chat: the start (the greeting, the sentence for a first or a
// returning visit, the button that starts a part, or the week-end card), the goodbye after a pause,
// and the status while the tab loads or fails. The minutes are a corner pill, never a big line.

import { useState } from "react";

import type { Key } from "@/i18n/he";
import { Avatar } from "@/components/avatar/Avatar";
import { useMyAvatar } from "@/components/avatar/useMyAvatar";
import { MinutesPill } from "@/components/chat/MinutesPill";
import { WeekEndCard } from "@/components/chat/WeekEndCard";
import { PremiumDialog } from "@/components/PremiumDialog";
import { useT } from "@/i18n/form";
import { minutesPhrase, resetDayName } from "@/lib/chat";

export function TalkStart({
  greetingLine,
  minutes,
  resetAt,
  firstTime,
  weekClosed,
  starting,
  startError,
  onBegin,
}: Readonly<{
  greetingLine: string;
  minutes: number;
  resetAt: string;
  firstTime: boolean;
  weekClosed: boolean;
  starting: boolean;
  startError: Key | null;
  onBegin: () => void;
}>) {
  const t = useT();
  const avatar = useMyAvatar();
  const [premiumOpen, setPremiumOpen] = useState(false);
  return (
    <section className="talk-start">
      <div className="talk-corners">
        <MinutesPill minutes={minutes} />
      </div>
      <div className="talk-start__top">
        <h1 className="title" style={{ fontSize: 35 }}>
          {greetingLine}
        </h1>
        {weekClosed ? null : (
          <p className="talk-start__body">{t(firstTime ? "talkFirstBody" : "talkReturnBody")}</p>
        )}
      </div>
      <div className="grow-column">
        <Avatar kind={avatar} className="talk-start__orb" />
      </div>
      {weekClosed ? (
        <WeekEndCard resetDay={resetDayName(resetAt)} onPremium={() => setPremiumOpen(true)} />
      ) : (
        <button type="button" className="cta" disabled={starting} onClick={onBegin}>
          {t(firstTime ? "talkCta" : "continueCta")}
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

export function TalkBye({
  minutes,
  starting,
  startError,
  onBegin,
}: Readonly<{ minutes: number; starting: boolean; startError: Key | null; onBegin: () => void }>) {
  const t = useT();
  const avatar = useMyAvatar();
  return (
    <section className="talk-bye">
      <Avatar kind={avatar} size={110} />
      <h2 className="talk-bye__title">{t("byeTitle")}</h2>
      <p className="talk-bye__body">{t("byeText", { minutes: minutesPhrase(t, minutes) })}</p>
      <button type="button" className="cta" disabled={starting} onClick={onBegin}>
        {t("continueCta")}
      </button>
      {startError !== null ? (
        <p role="alert" className="talk-notice">
          {t(startError)}
        </p>
      ) : null}
    </section>
  );
}

/** The greeting stays while the tab loads; a failure says so, with a try again. */
export function TalkStatus({
  greetingLine,
  failed,
  onRetry,
}: Readonly<{ greetingLine: string; failed: boolean; onRetry: () => void }>) {
  const t = useT();
  const avatar = useMyAvatar();
  return (
    <section className="talk-start" aria-busy={!failed}>
      <div className="talk-start__top">
        <h1 className="title" style={{ fontSize: 35 }}>
          {greetingLine}
        </h1>
      </div>
      <div className="grow-column">
        <Avatar kind={avatar} className="talk-start__orb" />
      </div>
      {failed ? (
        <>
          <p role="alert" className="talk-notice">
            {t("errorGeneric")}
          </p>
          <button type="button" className="cta" onClick={onRetry}>
            {t("retry")}
          </button>
        </>
      ) : null}
    </section>
  );
}
