import { useT } from "@/i18n/form";

import { Dialog } from "./Dialog";

/**
 * What Premium would give. There is no purchase yet: the dialog says so, and nothing here saves
 * anything. Premium is a demo flag on the account, and the settings only open this dialog.
 */
export function PremiumDialog({ onClose }: Readonly<{ onClose: () => void }>) {
  const t = useT();
  return (
    <Dialog titleId="premium-title" onClose={onClose}>
      <h2 id="premium-title" className="dialog__title dialog__title--center">
        {t("premiumTitle")}
      </h2>
      <p className="premium__perk">
        <span className="premium__icon" aria-hidden="true">
          ⏱
        </span>
        {t("premiumPerk")}
      </p>
      <div className="premium__note">
        <p>{t("premiumSoon")}</p>
        <p>{t("premiumDemo")}</p>
      </div>
      <div className="dialog__actions dialog__actions--center">
        <button type="button" className="ghost-button" onClick={onClose}>
          {t("close")}
        </button>
      </div>
    </Dialog>
  );
}
