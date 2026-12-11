// The stop: the chat gives way to a calm screen with a human's help first (ERAN, in a new tab or by
// phone). Only after "אני מוכנה לחזור" does the 0-10 question come. The score sets the band:
// 0-3 stays here with the help, 4-6 and 7-10 go back to the chat.

import { useState } from "react";

import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { ACCOUNT_DELETING, errorKey } from "@/api/errors";
import type { CheckInBand } from "@/api/types";
import { ERAN_ONLINE_HELP_URL } from "@/components/HelpButton";
import { Avatar } from "@/components/avatar/Avatar";
import { useMyAvatar } from "@/components/avatar/useMyAvatar";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

type Stage = { name: "stop" } | { name: "scale" } | { name: "result"; band: CheckInBand };
const SCORES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const;

export function StopScreen({
  partId,
  onBack,
  onEnded,
}: Readonly<{ partId: string; onBack: () => void; onEnded: () => void }>) {
  const t = useT();
  const avatar = useMyAvatar();
  const [stage, setStage] = useState<Stage>({ name: "stop" });
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Key | null>(null);

  async function checkIn(score: number) {
    setBusy(true);
    setFailure(null);
    try {
      const result = await api.checkIn(partId, score);
      setStage({ name: "result", band: result.band });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && error.code !== ACCOUNT_DELETING) {
        onEnded(); // the part is no longer active: back to the start
        return;
      }
      setFailure(errorKey(error, "other"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stop-screen">
      {stage.name === "stop" ? (
        <>
          <Avatar kind={avatar} mode="calm" />
          <h2 className="stop-screen__title">{t("stopTitle")}</h2>
          <p className="stop-screen__body">{t("stopBody")}</p>
          <EranCard />
          <p className="stop-screen__body">{t("stopReadyHint")}</p>
          <button type="button" className="ghost-button" onClick={() => setStage({ name: "scale" })}>
            {t("stopReady")}
          </button>
        </>
      ) : null}

      {stage.name === "scale" ? (
        <>
          <h2 className="stop-screen__title">{t("scaleQuestion")}</h2>
          <fieldset className="scale">
            <legend className="sr-only">{t("scaleLabel")}</legend>
            {SCORES.map((score) => (
              <button
                key={score}
                type="button"
                className="scale__button"
                disabled={busy}
                onClick={() => checkIn(score)}
              >
                {score}
              </button>
            ))}
          </fieldset>
          <div className="scale__anchors">
            <span>{t("scaleLow")}</span>
            <span>{t("scaleHigh")}</span>
          </div>
          {failure !== null ? (
            <p role="alert" className="talk-notice">
              {t(failure)}
            </p>
          ) : null}
        </>
      ) : null}

      {stage.name === "result" && stage.band === "help" ? (
        <>
          <h2 className="stop-screen__title">{t("helpThanksTitle")}</h2>
          <p className="stop-screen__body">{t("helpThanksBody")}</p>
          <EranCard />
          <button type="button" className="ghost-button" onClick={() => setStage({ name: "stop" })}>
            {t("retryLater")}
          </button>
        </>
      ) : null}

      {stage.name === "result" && stage.band !== "help" ? (
        <>
          <h2 className="stop-screen__title">
            {t(stage.band === "careful" ? "carefulTitle" : "normalTitle")}
          </h2>
          <p className="stop-screen__body">
            {t(stage.band === "careful" ? "carefulBody" : "normalBody")}
          </p>
          <button type="button" className="cta cta--small" onClick={onBack}>
            {t("backToChat")}
          </button>
        </>
      ) : null}
    </div>
  );
}

function EranCard() {
  const t = useT();
  return (
    <section className="eran-card" aria-label={t("eranTitle")}>
      <p className="eran-card__title">{t("eranTitle")}</p>
      <p className="eran-card__sub">{t("eranSub")}</p>
      <a className="eran-card__chat" href={ERAN_ONLINE_HELP_URL} target="_blank" rel="noopener noreferrer">
        {t("eranChat")}
        <span className="sr-only">{t("newTab")}</span>
      </a>
      <a className="eran-card__call" href="tel:1201">
        {t("helpCall")}
      </a>
    </section>
  );
}
