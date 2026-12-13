// The minutes left this week, in a corner of the screen. Yellow at 10 minutes or less, never red.
// On a phone the talk tab hides the week's word (index.css), so the pill is the number and the unit.

import { useT } from "@/i18n/form";
import { cn } from "@/lib/utils";

export function MinutesPill({ minutes }: Readonly<{ minutes: number }>) {
  const t = useT();
  return (
    <p className={cn("corner-pill", minutes <= 10 && "corner-pill--low")}>
      {t("minutesPill", { minutes })}
      <span className="corner-pill__week"> {t("minutesWeek")}</span>
    </p>
  );
}
