// The progress email, at the top of "המסע שלי", above the trail. An email comes after four weeks of
// talks, which the server counts. Before that the card says what the email will hold and fills the
// pips for the weeks already talked. When it may be asked for, the button sends it, with a consent
// line under it. After the request, the card says the email is on its way, for this visit only: a new
// visit reads the status again.

import { useId } from "react";

import { useT } from "@/i18n/form";

import { useProgressEmail, type ProgressStatus, type SendState } from "./useProgressEmail";

/** The talk weeks one email needs; the server counts them. */
const WEEKS_PER_EMAIL = 4;
const PIP_SLOTS = [1, 2, 3, 4];

type LoadedStatus = Exclude<ProgressStatus, { kind: "loading" }>;

export function ProgressEmailCard() {
  const t = useT();
  const headingId = useId();
  const { status, send, ask, reload } = useProgressEmail();
  if (status.kind === "loading") return null;

  return (
    <section className="glass progress-email" aria-labelledby={headingId}>
      <h2 id={headingId} className="progress-email__title">
        <span aria-hidden="true">✉</span> {t("progressEmailTitle")}
      </h2>
      <CardBody status={status} send={send} onAsk={ask} onRetry={reload} />
    </section>
  );
}

function CardBody({
  status,
  send,
  onAsk,
  onRetry,
}: Readonly<{ status: LoadedStatus; send: SendState; onAsk: () => Promise<void>; onRetry: () => void }>) {
  if (status.kind === "failed") return <LoadFailed onRetry={onRetry} />;
  if (send === "sent") return <SentLine />;
  if (!status.email.eligible) return <NotYetLine weeksNeeded={status.email.weeks_needed} />;
  return <EligibleLine sending={send === "sending"} failed={send === "failed"} onAsk={onAsk} />;
}

function NotYetLine({ weeksNeeded }: Readonly<{ weeksNeeded: number }>) {
  const t = useT();
  const filled = WEEKS_PER_EMAIL - weeksNeeded;
  return (
    <>
      <p className="progress-email__text">{t("progressEmailNotYet")}</p>
      <div className="pips" aria-hidden="true">
        {PIP_SLOTS.map((slot) => (
          <i key={slot} data-on={slot <= filled ? "true" : "false"} />
        ))}
      </div>
    </>
  );
}

function EligibleLine({
  sending,
  failed,
  onAsk,
}: Readonly<{ sending: boolean; failed: boolean; onAsk: () => Promise<void> }>) {
  const t = useT();
  return (
    <>
      <p className="progress-email__text">{t("progressEmailHolds")}</p>
      <button type="button" className="cta" disabled={sending} onClick={onAsk}>
        {sending ? t("progressEmailSending") : t("progressEmailButton")}
      </button>
      <p className="progress-email__consent">{t("progressEmailConsent")}</p>
      {failed ? (
        <p role="alert" className="progress-email__error">
          {t("progressEmailError")}
        </p>
      ) : null}
    </>
  );
}

function SentLine() {
  const t = useT();
  return (
    <>
      <output className="progress-email__sent">{t("progressEmailSent")}</output>
      <p className="progress-email__text">{t("progressEmailNext")}</p>
    </>
  );
}

function LoadFailed({ onRetry }: Readonly<{ onRetry: () => void }>) {
  const t = useT();
  return (
    <>
      <p role="alert" className="progress-email__error">
        {t("progressEmailLoadError")}
      </p>
      <button type="button" className="cta cta--small" onClick={onRetry}>
        {t("progressEmailRetry")}
      </button>
    </>
  );
}
