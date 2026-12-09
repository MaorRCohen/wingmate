// The one question on the card: its number, the answer box, and the three buttons. On a phone the
// buttons take the short words.

import { useId } from "react";

import type { Question } from "@/api/types";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

export function QuestionCard({
  question,
  total,
  draft,
  saved,
  saving,
  problem,
  previous,
  next,
  wide,
  onDraft,
  onPrevious,
  onNext,
  onSave,
}: Readonly<{
  question: Question;
  total: number;
  draft: string;
  saved: boolean;
  saving: boolean;
  problem: Key | null;
  previous: boolean;
  next: boolean;
  wide: boolean;
  onDraft: (text: string) => void;
  onPrevious: () => void;
  onNext: () => void;
  onSave: () => void;
}>) {
  const t = useT();
  const headingId = useId();
  const empty = draft.trim() === "";
  return (
    <section className="qcard glass" aria-labelledby={headingId}>
      <p className="qcard__counter">{t("questionCounter", { order: question.order, total })}</p>
      <h2 id={headingId} className="qcard__question">
        {question.text}
      </h2>
      <textarea
        className="qcard__answer"
        aria-label={t("answerLabel")}
        placeholder={t("answerPlaceholder")}
        value={draft}
        onChange={(event) => onDraft(event.target.value)}
      />
      <div className="qcard__nav">
        <button type="button" className="ghost-button" disabled={!previous} onClick={onPrevious}>
          {wide ? t("prevQuestion") : t("prevQuestionShort")}
        </button>
        <button type="button" className="cta" disabled={saving || empty} onClick={onSave}>
          {t("saveAnswer")}
        </button>
        <button type="button" className="ghost-button" disabled={!next} onClick={onNext}>
          {wide ? t("nextQuestion") : t("nextQuestionShort")}
        </button>
      </div>
      {saved ? (
        <p role="status" className="qcard__saved">
          {t("answerSaved")}
        </p>
      ) : null}
      {problem === null ? null : (
        <p role="alert" className="notice">
          {t(problem)}
        </p>
      )}
    </section>
  );
}
