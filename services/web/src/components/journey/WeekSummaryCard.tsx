// "סיכום השבוע": how the user felt in the week, and the small step the user chose. The topics are
// the assistant's own internal notes, so they are not shown. A week with no summary yet says so;
// when insight-service could not be reached, it says that.

import { useId } from "react";

import type { JourneyWeek } from "@/api/types";
import { useT } from "@/i18n/form";

import { FeelingChipList } from "./FeelingChipList";

export function WeekSummaryCard({ week }: Readonly<{ week: JourneyWeek }>) {
  const t = useT();
  const headingId = useId();
  if (week.feelings === null) {
    return (
      <section className="glass week-summary" aria-labelledby={headingId}>
        <h2 id={headingId} className="week-summary__title">{t("weekSummaryTitle")}</h2>
        <p className="muted">{t("errorUnavailable")}</p>
      </section>
    );
  }
  const feelings = week.feelings;
  const task = week.task;
  if (feelings.length === 0 && task === null) {
    return (
      <section className="glass week-summary" aria-labelledby={headingId}>
        <h2 id={headingId} className="week-summary__title">{t("weekSummaryTitle")}</h2>
        <p className="muted">{t("summaryPending")}</p>
      </section>
    );
  }
  return (
    <section className="glass week-summary" aria-labelledby={headingId}>
      <h2 id={headingId} className="week-summary__title">{t("weekSummaryTitle")}</h2>
      {feelings.length === 0 ? null : (
        <div className="week-summary__row">
          <span className="week-summary__key">{t("summaryFeelings")}</span>
          <FeelingChipList feelings={feelings} />
        </div>
      )}
      {task === null ? null : (
        <div className="week-summary__row">
          <span className="week-summary__key">{t("summaryTask")}</span>
          <span>
            {task.text}
            {task.status === "done" ? <span className="week-summary__done"> {t("taskDone")}</span> : null}
          </span>
        </div>
      )}
    </section>
  );
}
