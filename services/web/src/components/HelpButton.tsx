import { useState } from "react";

import { useT } from "@/i18n/form";

import { Dialog } from "./Dialog";

/**
 * The red help button. It is rendered by the app screens only (never on signup, login or the
 * tutorial). Its label follows the address form; the dialog gives ער״ן as a call link.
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
          <h2 id="help-title" className="dialog__title">
            {t("helpTitle")}
          </h2>
          <p className="dialog__text">{t("helpText")}</p>
          <a className="call-link" href="tel:1201">
            {t("helpCall")}
          </a>
          <div className="dialog__actions">
            <button type="button" className="ghost-button" onClick={() => setOpen(false)}>
              {t("close")}
            </button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}
