// The messages of one part, oldest first: each reply's text (with its 📖 markers), the research card
// that a 📖 opens under it, and the ERAN line under a reply that asks for it. The thinking dots come last.

import type { RefObject } from "react";

import type { Citation } from "@/api/types";
import { useT } from "@/i18n/form";
import { researchFor } from "@/lib/chat";
import { cn } from "@/lib/utils";

import { ReplyText } from "./ReplyText";
import { ResearchCard } from "./ResearchCard";

export type ChatEntry = {
  key: number;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  discreet: boolean; // the ERAN line under this reply
};

/** The research card that is open: the entry it sits under, and the citation it shows. */
export type OpenCard = { entry: number; id: string } | null;

export function MessageList({
  listRef,
  entries,
  thinking,
  openCard,
  onToggleCard,
  onCloseCard,
}: Readonly<{
  listRef: RefObject<HTMLDivElement | null>;
  entries: ChatEntry[];
  thinking: boolean;
  openCard: OpenCard;
  onToggleCard: (entry: number, id: string) => void;
  onCloseCard: () => void;
}>) {
  const t = useT();
  return (
    <div className="chat-messages" role="log" ref={listRef}>
      {entries.length === 0 ? <p className="chat-empty">{t("chatEmpty")}</p> : null}
      {entries.map((entry) => (
        <MessageEntry
          key={entry.key}
          entry={entry}
          openId={openCard?.entry === entry.key ? openCard.id : null}
          onToggle={(id) => onToggleCard(entry.key, id)}
          onCloseCard={onCloseCard}
        />
      ))}
      {thinking ? (
        <output className="dots-bubble" aria-label={t("thinkingLabel")}>
          <i />
          <i />
          <i />
        </output>
      ) : null}
    </div>
  );
}

function MessageEntry({
  entry,
  openId,
  onToggle,
  onCloseCard,
}: Readonly<{
  entry: ChatEntry;
  openId: string | null;
  onToggle: (id: string) => void;
  onCloseCard: () => void;
}>) {
  const t = useT();
  const card = openId === null ? undefined : researchFor(entry.citations, openId);
  return (
    <div className="chat-entry">
      <div className={cn("chat-msg", entry.role === "user" ? "chat-msg--me" : "chat-msg--bot")}>
        {entry.role === "assistant" ? (
          <ReplyText text={entry.text} citations={entry.citations} openId={openId} onToggle={onToggle} />
        ) : (
          entry.text
        )}
      </div>
      {card !== undefined ? <ResearchCard card={card} onClose={onCloseCard} /> : null}
      {entry.discreet ? <p className="discreet-line">{t("eranDiscreet")}</p> : null}
    </div>
  );
}
