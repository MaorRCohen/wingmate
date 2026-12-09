// The confirmation before the conversation pauses. Nothing is lost: the part can be resumed.

import { useT } from "@/i18n/form";
import { Dialog } from "@/components/Dialog";

export function PauseDialog({
  busy,
  onConfirm,
  onStay,
}: Readonly<{ busy: boolean; onConfirm: () => void; onStay: () => void }>) {
  const t = useT();
  return (
    <Dialog titleId="pause-title" onClose={onStay}>
      <h2 id="pause-title" className="dialog__title dialog__title--center">
        {t("pauseTitle")}
      </h2>
      <p className="dialog__text dialog__text--center">{t("pauseText")}</p>
      <div className="dialog__stack">
        <button type="button" className="cta" disabled={busy} onClick={onConfirm}>
          {t("pauseConfirm")}
        </button>
        <button type="button" className="ghost-button" disabled={busy} onClick={onStay}>
          {t("pauseStay")}
        </button>
      </div>
    </Dialog>
  );
}
