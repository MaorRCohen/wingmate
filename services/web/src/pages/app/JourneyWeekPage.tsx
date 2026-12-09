// One week of the journey: its summary, its conversation (read only), and the way to delete the
// conversation. The memories stay: the dialog says so.

import { useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { HistoryMessage, JourneyWeek } from "@/api/types";
import { MessageList, type ChatEntry, type OpenCard } from "@/components/chat/MessageList";
import { DeleteWeekDialog } from "@/components/journey/DeleteWeekDialog";
import { WeekSummaryCard } from "@/components/journey/WeekSummaryCard";
import { useWeekData } from "@/components/journey/useWeekData";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { markWeekDeleted, useDeletedWeeks } from "@/lib/deletedWeeks";
import { weekRange } from "@/lib/journey";

export function JourneyWeekPage() {
  const t = useT();
  const navigate = useNavigate();
  const { weekId = "" } = useParams();
  const data = useWeekData(weekId);

  if (data.status === "loading") return <p className="subtitle">{t("loadingText")}</p>;
  if (data.status === "missing") {
    return (
      <>
        <button type="button" className="back" onClick={() => navigate("/app/journey")}>
          {t("backToJourney")}
        </button>
        <p className="muted">{t("weekNotFound")}</p>
      </>
    );
  }
  if (data.status === "error") {
    return (
      <p role="alert" className="notice">
        {t(data.problem)}
      </p>
    );
  }
  return (
    <WeekContent key={data.week.week_id} week={data.week} isCurrent={data.isCurrent} messages={data.messages} />
  );
}

function WeekContent({
  week,
  isCurrent,
  messages,
}: Readonly<{ week: JourneyWeek; isCurrent: boolean; messages: HistoryMessage[] }>) {
  const t = useT();
  const navigate = useNavigate();
  const deleted = useDeletedWeeks().has(week.week_id);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Key | null>(null);
  const [openCard, setOpenCard] = useState<OpenCard>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const range = weekRange(week.starts_on);
  const entries: ChatEntry[] = messages.map((message) => ({
    key: Date.parse(message.created_at),
    role: message.role,
    text: message.text,
    citations: message.citations,
    discreet: false,
  }));

  async function confirmDelete() {
    setBusy(true);
    setProblem(null);
    try {
      await api.deleteWeek(week.week_id);
      markWeekDeleted(week.week_id);
      setDialogOpen(false);
    } catch (error: unknown) {
      setProblem(errorKey(error, "other"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="back" onClick={() => navigate("/app/journey")}>
        {t("backToJourney")}
      </button>
      <h1 className="title" style={{ fontSize: 24 }}>
        {isCurrent ? t("thisWeekDates", { dates: range }) : range}
      </h1>
      {deleted ? (
        <p className="muted">{t("weekConversationsDeleted")}</p>
      ) : (
        <>
          <WeekSummaryCard week={week} />
          <section className="week-conversation" aria-label={t("conversationsTitle")}>
            <h2 className="week-conversation__title">{t("conversationsTitle")}</h2>
            {entries.length === 0 ? (
              <p className="muted">{t("noConversation")}</p>
            ) : (
              <MessageList
                listRef={listRef}
                entries={entries}
                thinking={false}
                openCard={openCard}
                onToggleCard={(entry, id) =>
                  setOpenCard((current) => (current?.entry === entry && current.id === id ? null : { entry, id }))
                }
                onCloseCard={() => setOpenCard(null)}
              />
            )}
          </section>
          {entries.length === 0 ? null : (
            <button type="button" className="delete-week" onClick={() => setDialogOpen(true)}>
              {t("deleteConversations")}
            </button>
          )}
        </>
      )}
      {dialogOpen ? (
        <DeleteWeekDialog
          range={range}
          busy={busy}
          problem={problem}
          onConfirm={() => void confirmDelete()}
          onKeep={() => setDialogOpen(false)}
        />
      ) : null}
    </>
  );
}
