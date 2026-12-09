// Shown in place of the composer once the week's free minutes are used up.

import { useT } from "@/i18n/form";

export function WeekEndCard({
  resetDay,
  onPremium,
}: Readonly<{ resetDay: string; onPremium: () => void }>) {
  const t = useT();
  return (
    <section className="week-end" aria-labelledby="week-end-title">
      <h2 id="week-end-title" className="week-end__title">
        {t("weekEndTitle")}
      </h2>
      <p className="week-end__body">
        {t("weekEndBody")}{" "}
        <button type="button" className="inline-premium" onClick={onPremium}>
          {t("premiumLink")}
        </button>
      </p>
      <p className="week-end__when">{t("weekEndWhen", { day: resetDay })}</p>
    </section>
  );
}
