import { useState } from "react";

import { useT } from "@/i18n/form";

import { Dialog } from "./Dialog";

/** The ער"ן help page: online chat, WhatsApp, SMS and email, in a new tab. */
export const ERAN_ONLINE_HELP_URL = "https://www.eran.org.il/online-emotional-help/";

/**
 * The red help button. It is rendered by the app screens only (never on signup, login or the
 * tutorial). Its label follows the address form. The dialog gives two ways to reach ער"ן: the help
 * page, in a new tab, and the phone number (1201), and nothing else.
 */
export function HelpButton() {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="help" aria-haspopup="dialog" onClick={() => setOpen(true)}>
        {t("helpButton")}
      </button>
      {open ? (
        <Dialog titleId="help-title" onClose={() => setOpen(false)}>
          <h2 id="help-title" className="dialog__title dialog__title--center">
            {t("helpTitle")}
          </h2>
          <p className="dialog__text dialog__text--center">{t("helpText")}</p>
          <div className="dialog__stack">
            <a
              className="call-link"
              href={ERAN_ONLINE_HELP_URL}
              target="_blank"
              rel="noopener noreferrer"
            >
              {t("helpSite")}
            </a>
            <a className="ghost-button" href="tel:1201">
              {t("helpCall")}
            </a>
          </div>
          <div className="dialog__actions dialog__actions--center">
            <button type="button" className="ghost-button" onClick={() => setOpen(false)}>
              {t("close")}
            </button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}
