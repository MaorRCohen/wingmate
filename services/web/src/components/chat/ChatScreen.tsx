// The conversation for one part. The orb and its state sit on top, the messages in the middle, and
// the composer (or the week-end card) at the foot. The minutes and the pause sit in the top corners.
// A stop replaces the whole screen with the stop screen until the check-in clears it.

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { ACCOUNT_DELETING, errorKey, IN_CRISIS } from "@/api/errors";
import type { Budget, ChatReply, HistoryMessage } from "@/api/types";
import { Avatar } from "@/components/avatar/Avatar";
import type { AvatarMode } from "@/components/avatar/motion";
import { useMyAvatar } from "@/components/avatar/useMyAvatar";
import { PremiumDialog } from "@/components/PremiumDialog";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { resetDayName } from "@/lib/chat";
import { useCompactScreen } from "@/lib/layout";

import { Composer, type Banner } from "./Composer";
import { MessageList, type ChatEntry, type OpenCard } from "./MessageList";
import { MinutesPill } from "./MinutesPill";
import { PauseDialog } from "./PauseDialog";
import { failureOutcome, type FailureOutcome } from "./sendFailure";
import { StopScreen } from "./StopScreen";
import { WeekEndCard } from "./WeekEndCard";

/** After this long the orb says the reply is taking a while (the reply itself is not limited). */
export const LONG_WAIT_MS = 6000;

type Phase = "idle" | "thinking" | "stop" | "weekEnd";

function historyEntries(history: HistoryMessage[]): ChatEntry[] {
  return history.map((message, index) => ({
    key: index + 1,
    role: message.role,
    text: message.text,
    citations: message.citations,
    discreet: false,
  }));
}

/** The orb's state line: listening, or thinking (and, after a while, the longer line). */
function orbStateKey(thinking: boolean, longWait: boolean): Key {
  if (!thinking) return "listening";
  return longWait ? "thinkingLong" : "thinking";
}

/**
 * The avatar's mode. A phone shows a still poster: the 3D stage is not made there, and the state line
 * still says what the persona is doing.
 */
function avatarModeFor(compact: boolean, thinking: boolean): AvatarMode {
  if (compact) return "still";
  return thinking ? "thinking" : "listening";
}

/** A reply that uses up the week, or carries the week's end, closes the composer. */
function endsWeek(reply: ChatReply): boolean {
  return reply.week_closed || reply.week_end_message !== null;
}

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
  const avatar = useMyAvatar();
  const [entries, setEntries] = useState<ChatEntry[]>(() => historyEntries(history));
  const nextKey = useRef(history.length + 1);
  const [minutes, setMinutes] = useState(startMinutes);
  const [phase, setPhase] = useState<Phase>("idle");
  const [longWait, setLongWait] = useState(false);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<Key | null>(null);
  const [banner, setBanner] = useState<Banner>(null);
  const [openCard, setOpenCard] = useState<OpenCard>(null);
  const [premiumOpen, setPremiumOpen] = useState(false);
  const [pauseOpen, setPauseOpen] = useState(false);
  const [pausing, setPausing] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  // The newest message is in view.
  useEffect(() => {
    const list = listRef.current;
    if (list !== null) list.scrollTop = list.scrollHeight;
  }, [entries, phase]);

  const thinking = phase === "thinking";
  const compact = useCompactScreen();
  const closeCard = useCallback(() => setOpenCard(null), []);
  const toggleCard = useCallback(
    (entry: number, id: string) =>
      setOpenCard((current) => (current?.entry === entry && current.id === id ? null : { entry, id })),
    [],
  );

  function showReply(reply: ChatReply) {
    const key = nextKey.current++;
    setEntries((list) => [
      ...list,
      {
        key,
        role: "assistant",
        text: reply.text,
        citations: reply.citations,
        discreet: reply.show_discreet_line,
      },
    ]);
    setMinutes(reply.minutes_left);
    if (reply.time_notice !== null) setBanner({ premium: reply.time_notice.premium_link !== null });
    setPhase(endsWeek(reply) ? "weekEnd" : "idle");
  }

  function showFailure(outcome: FailureOutcome) {
    switch (outcome.kind) {
      case "notice":
        setNotice(outcome.key);
        return;
      case "weekEnd":
        setPhase("weekEnd");
        return;
      case "stop":
        setPhase("stop");
        return;
      case "ended":
        onEnded();
        return;
    }
  }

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
      // A stop keeps the user's message on the server; the stop screen takes over.
      if (answer.type === "stop") setPhase("stop");
      else showReply(answer);
    } catch (error) {
      // Not kept on the server: the message goes back into the box, and its bubble goes.
      setEntries((list) => list.filter((entry) => entry.key !== userKey));
      setDraft(text);
      setPhase("idle");
      showFailure(await failureOutcome(error));
    } finally {
      window.clearTimeout(slow);
      setLongWait(false);
    }
  }

  async function pause() {
    setPausing(true);
    try {
      await api.pausePart(partId);
      onPaused(minutes);
    } catch (error) {
      setPauseOpen(false);
      if (error instanceof ApiError && error.code === IN_CRISIS) {
        setPhase("stop"); // a check-in is due first
        return;
      }
      if (error instanceof ApiError && error.status === 409 && error.code !== ACCOUNT_DELETING) {
        onPaused(minutes); // already over: the same goodbye
        return;
      }
      setNotice(errorKey(error, "other"));
    } finally {
      setPausing(false);
    }
  }

  const openPremium = () => setPremiumOpen(true);

  return (
    <section className="talk-chat">
      {phase === "stop" ? (
        <StopScreen partId={partId} onBack={() => setPhase("idle")} onEnded={onEnded} />
      ) : (
        <>
          <div className="talk-head">
            <div className="talk-corners">
              <button type="button" className="corner-button" onClick={() => setPauseOpen(true)}>
                {t("pauseCorner")}
              </button>
              <MinutesPill minutes={minutes} />
            </div>

            <div className="chat-hero">
              <Avatar
                kind={avatar}
                mode={avatarModeFor(compact, thinking)}
                className="chat-orb"
              />
              <p className="chat-state">{t(orbStateKey(thinking, longWait))}</p>
            </div>
          </div>

          <MessageList
            listRef={listRef}
            entries={entries}
            thinking={thinking}
            openCard={openCard}
            onToggleCard={toggleCard}
            onCloseCard={closeCard}
          />

          {phase === "weekEnd" ? (
            <WeekEndCard resetDay={resetDayName(budget.next_reset_at)} onPremium={openPremium} />
          ) : (
            <Composer
              draft={draft}
              thinking={thinking}
              notice={notice}
              banner={banner}
              minutes={minutes}
              onDraftChange={setDraft}
              onSubmit={send}
              onPremium={openPremium}
              onDismissBanner={() => setBanner(null)}
            />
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
