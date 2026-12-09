// The one-time notice at 10 minutes or less, above the composer. Premium opens the dialog; ✕ closes
// the notice for this visit. Without Premium's link (after a risk alert) the text is the short one.

import { useT } from "@/i18n/form";
import { minutesPhrase } from "@/lib/chat";

export function TimeBanner({
  minutes,
  premium,
  onPremium,
  onClose,
}: Readonly<{ minutes: number; premium: boolean; onPremium: () => void; onClose: () => void }>) {
  const t = useT();
  const phrase = minutesPhrase(t, minutes);
  return (
    <div className="time-banner">
      <p className="time-banner__text">
        {premium ? (
          <>
            {t("timeNotice", { minutes: phrase })}{" "}
            <button type="button" className="inline-premium" onClick={onPremium}>
              {t("premiumLink")}
            </button>
          </>
        ) : (
          t("timeNoticeShort", { minutes: phrase })
        )}
      </p>
      <button type="button" className="time-banner__close" aria-label={t("close")} onClick={onClose}>
        ✕
      </button>
    </div>
  );
}
