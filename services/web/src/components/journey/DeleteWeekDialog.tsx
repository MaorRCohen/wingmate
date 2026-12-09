// The question before a week's conversations go. It says what goes, and what stays (the memories).

import { useId } from "react";

import { Dialog } from "@/components/Dialog";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

export function DeleteWeekDialog({
  range,
  busy,
  problem,
  onConfirm,
  onKeep,
}: Readonly<{
  range: string;
  busy: boolean;
  problem: Key | null;
  onConfirm: () => void;
  onKeep: () => void;
}>) {
  const t = useT();
  const titleId = useId();
  return (
    <Dialog titleId={titleId} onClose={onKeep}>
      <h2 id={titleId} className="dialog__title">
        {t("deleteWeekTitle", { range })}
      </h2>
      <p className="dialog__text">{t("deleteWeekBody")}</p>
      {problem === null ? null : (
        <p role="alert" className="notice">
          {t(problem)}
        </p>
      )}
      <div className="dialog__actions">
        <button type="button" className="danger-button" disabled={busy} onClick={onConfirm}>
          {t("deleteWeekConfirm")}
        </button>
        <button type="button" className="ghost-button" onClick={onKeep}>
          {t("deleteWeekKeep")}
        </button>
      </div>
    </Dialog>
  );
}
