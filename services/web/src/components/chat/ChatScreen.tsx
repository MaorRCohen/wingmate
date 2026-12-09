// The conversation for one part. The orb and its state sit on top, the messages in the middle, and
// the composer (or the week-end card) at the foot. The minutes and the pause sit in the top corners.
// A stop replaces the whole screen with the stop screen until the check-in clears it.

import { useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { errorKey } from "@/api/errors";
import type { Budget, Citation, HistoryMessage } from "@/api/types";
import { Orb } from "@/components/Orb";
import { PremiumDialog } from "@/components/PremiumDialog";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { minutesPhrase, resetDayName, researchFor } from "@/lib/chat";
import { cn } from "@/lib/utils";

import { MinutesPill } from "./MinutesPill";
import { PauseDialog } from "./PauseDialog";
import { ReplyText } from "./ReplyText";
import { ResearchCard } from "./ResearchCard";
import { StopScreen } from "./StopScreen";
import { WeekEndCard } from "./WeekEndCard";

/** After this long the orb says the reply is taking a while (the reply itself is not limited). */
export const LONG_WAIT_MS = 6000;

type Entry = {
  key: number;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  discreet: boolean; // the ERAN line under this reply
};

type Phase = "idle" | "thinking" | "stop" | "weekEnd";

export function ChatScreen({
  partId,
  history,
  minutes: startMinutes,
  budget,
  onPaused,
  onEnded,
}: Readonly<{
  partId: string;
  history: HistoryMessage[];
  minutes: number;
  budget: Budget;
  onPaused: (minutes: number) => void;
  onEnded: () => void;
}>) {
  const t = useT();
  const [entries, setEntries] = useState<Entry[]>(() =>
    history.map((message, index) => ({
      key: index + 1,
      role: message.role,
      text: message.text,
      citations: message.citations,
      discreet: false,
    })),
  );
  const nextKey = useRef(history.length + 1);
  const [minutes, setMinutes] = useState(startMinutes);
  const [phase, setPhase] = useState<Phase>("idle");
  const [longWait, setLongWait] = useState(false);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<Key | null>(null);
  const [timeBanner, setTimeBanner] = useState<{ premium: boolean } | null>(null);
  const [openCard, setOpenCard] = useState<{ entry: number; id: string } | null>(null);
  const [premiumOpen, setPremiumOpen] = useState(false);
  const [pauseOpen, setPauseOpen] = useState(false);
  const [pausing, setPausing] = useState(false);
  const messages = useRef<HTMLDivElement>(null);

  // The newest message is in view, and the page keeps the typing line in view too.
  useEffect(() => {
    const list = messages.current;
    if (list !== null) list.scrollTop = list.scrollHeight;
  }, [entries, phase]);

  const thinking = phase === "thinking";
  const stateText = thinking ? t(longWait ? "thinkingLong" : "thinking") : t("listening");

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (text === "" || phase !== "idle") return;

    const userKey = nextKey.current++;
    setDraft("");
    setNotice(null);
    setEntries((list) => [...list, { key: userKey, role: "user", text, citations: [], discreet: false }]);
    setPhase("thinking");
    const slow = window.setTimeout(() => setLongWait(true), LONG_WAIT_MS);

    try {
      const answer = await api.chat(partId, text);
      if (answer.type === "stop") {
        setPhase("stop"); // the user's message is kept on the server; the stop screen takes over
        return;
      }
      const replyKey = nextKey.current++;
      setEntries((list) => [
        ...list,
        {
          key: replyKey,
          role: "assistant",
          text: answer.text,
          citations: answer.citations,
          discreet: answer.show_discreet_line,
        },
      ]);
      setMinutes(answer.minutes_left);
      if (answer.time_notice !== null) {
        setTimeBanner({ premium: answer.time_notice.premium_link !== null });
      }
      setPhase(answer.week_closed || answer.week_end_message !== null ? "weekEnd" : "idle");
    } catch (error) {
      // Not kept on the server: the message goes back into the box, and the bubble goes.
      setEntries((list) => list.filter((entry) => entry.key !== userKey));
      setDraft(text);
      setPhase("idle");
      await afterFailure(error, text);
    } finally {
      window.clearTimeout(slow);
      setLongWait(false);
    }
  }

  async function afterFailure(error: unknown, text: string) {
    if (error instanceof ApiError && error.status === 503) {
      setNotice("chatTooSlow");
      return;
    }
    if (error instanceof ApiError && error.status === 409) {
      // 409 is three things: the week is used up, the part is in crisis (a check-in is due), or the
      // part is no longer active. The budget tells them apart, so the server's text is not read.
      try {
        const now = await api.budget();
        if (now.week_closed) {
          setPhase("weekEnd");
        } else if (now.active_part_id === partId) {
          setDraft(text);
          setPhase("stop");
        } else {
          onEnded();
        }
      } catch {
        setNotice("errorGeneric");
      }
      return;
    }
    setNotice(errorKey(error, "other"));
  }

  async function pause() {
    setPausing(true);
    try {
      await api.pausePart(partId);
      onPaused(minutes);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        onPaused(minutes); // already over: the same goodbye
        return;
      }
      setPauseOpen(false);
      setNotice(errorKey(error, "other"));
    } finally {
      setPausing(false);
    }
  }

  function toggleCard(entry: number, id: string) {
    setOpenCard((current) => (current?.entry === entry && current.id === id ? null : { entry, id }));
  }

  const resetDay = resetDayName(budget.next_reset_at);

  return (
    <section className="talk-chat">
      {phase === "stop" ? (
        <StopScreen
          partId={partId}
          onBack={() => setPhase("idle")}
          onEnded={onEnded}
        />
      ) : (
        <>
          <div className="talk-corners">
            <button type="button" className="corner-button" onClick={() => setPauseOpen(true)}>
              {t("pauseCorner")}
            </button>
            <MinutesPill minutes={minutes} />
          </div>

          <div className="chat-hero">
            <Orb className={cn("chat-orb", thinking && "orb--thinking")} />
            <p className="chat-state">{stateText}</p>
          </div>

          <div className="chat-messages" role="log" ref={messages}>
            {entries.length === 0 ? <p className="chat-empty">{t("chatEmpty")}</p> : null}
            {entries.map((entry) => {
              const open = openCard?.entry === entry.key ? openCard.id : null;
              const card = open === null ? undefined : researchFor(entry.citations, open);
              return (
                <div key={entry.key} className="chat-entry">
                  <div className={cn("chat-msg", entry.role === "user" ? "chat-msg--me" : "chat-msg--bot")}>
                    {entry.role === "assistant" ? (
                      <ReplyText
                        text={entry.text}
                        citations={entry.citations}
                        openId={open}
                        onToggle={(id) => toggleCard(entry.key, id)}
                      />
                    ) : (
                      entry.text
                    )}
                  </div>
                  {card !== undefined ? (
                    <ResearchCard card={card} onClose={() => setOpenCard(null)} />
                  ) : null}
                  {entry.discreet ? <p className="discreet-line">{t("eranDiscreet")}</p> : null}
                </div>
              );
            })}
            {thinking ? (
              <div className="dots-bubble" role="status" aria-label={t("thinkingLabel")}>
                <i />
                <i />
                <i />
              </div>
            ) : null}
          </div>

          {phase === "weekEnd" ? (
            <WeekEndCard resetDay={resetDay} onPremium={() => setPremiumOpen(true)} />
          ) : (
            <div className="talk-composer">
              {timeBanner !== null ? (
                <div className="time-banner">
                  <p className="time-banner__text">
                    {timeBanner.premium ? (
                      <>
                        {t("timeNotice", { minutes: minutesPhrase(t, minutes) })}{" "}
                        <button type="button" className="inline-premium" onClick={() => setPremiumOpen(true)}>
                          {t("premiumLink")}
                        </button>
                      </>
                    ) : (
                      t("timeNoticeShort", { minutes: minutesPhrase(t, minutes) })
                    )}
                  </p>
                  <button
                    type="button"
                    className="time-banner__close"
                    aria-label={t("close")}
                    onClick={() => setTimeBanner(null)}
                  >
                    ✕
                  </button>
                </div>
              ) : null}
              {notice !== null ? (
                <p role="alert" className="talk-notice">
                  {t(notice)}
                </p>
              ) : null}
              <form className="chat-box" onSubmit={send}>
                <input
                  className="chat-box__input"
                  value={draft}
                  placeholder={t("chatPlaceholder")}
                  aria-label={t("messageLabel")}
                  onChange={(event) => setDraft(event.target.value)}
                />
                <button
                  type="submit"
                  className="cta cta--small"
                  disabled={thinking || draft.trim() === ""}
                >
                  {t("send")}
                </button>
              </form>
            </div>
          )}
        </>
      )}

      {premiumOpen ? <PremiumDialog onClose={() => setPremiumOpen(false)} /> : null}
      {pauseOpen ? (
        <PauseDialog busy={pausing} onConfirm={pause} onStay={() => setPauseOpen(false)} />
      ) : null}
    </section>
  );
}
