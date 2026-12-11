// "המסע שלי": the trail of the weeks, from today back to the start. Each week opens its own page.

import { useSession } from "@/session/context";
import { JourneyTrail } from "@/components/journey/JourneyTrail";
import { ProgressEmailCard } from "@/components/journey/ProgressEmailCard";
import { useJourneyData } from "@/components/journey/useJourneyData";
import { useT } from "@/i18n/form";
import { buildTrail } from "@/lib/journey";
import { useDeletedWeeks } from "@/lib/deletedWeeks";
import { todayInWeekZone } from "@/lib/chat";

export function JourneyPage() {
  const t = useT();
  const { me } = useSession();
  const deleted = useDeletedWeeks();
  const data = useJourneyData();
  if (me === null) return null; // RequireAccount only lets a signed-in account here

  return (
    <>
      <h1 className="title" style={{ fontSize: 28 }}>
        {t("journeyTitle")}
      </h1>
      <p className="lead">{t("journeyLead")}</p>
      <ProgressEmailCard />
      {data.status === "loading" ?<p className="subtitle">{t("loadingText")}</p> : null}
      {data.status === "error" ? (
        <p role="alert" className="notice">
          {t(data.problem)}
        </p>
      ) : null}
      {data.status === "ready" ? (
        <JourneyTrail
          trail={buildTrail({
            weeks: data.weeks,
            consentAt: me.consent_at,
            answers: data.answers,
            today: todayInWeekZone(new Date()),
            deleted,
          })}
        />
      ) : null}
    </>
  );
}
