// The questionnaire: one question at a time, and under it the answers given so far, folded away.

import { useWideScreen } from "@/lib/layout";
import { useT } from "@/i18n/form";
import type { Answer } from "@/api/types";

import { QuestionCard } from "./QuestionCard";
import { useQuestionnaire, type AnswerEdit } from "./useQuestionnaire";

export function QuestionnaireView() {
  const t = useT();
  const wide = useWideScreen();
  const q = useQuestionnaire();

  if (q.loading) return <p className="subtitle">{t("loadingText")}</p>;
  if (q.failed !== null) {
    return (
      <p role="alert" className="notice">
        {t(q.failed)}
      </p>
    );
  }

  const total = q.questions.length;
  const answered = q.answers.length;
  const orderOf = new Map(q.questions.map((item) => [item.id, item.order]));
  const oldestFirst = [...q.answers].sort(
    (a, b) => (orderOf.get(a.question_id) ?? 0) - (orderOf.get(b.question_id) ?? 0),
  );

  return (
    <>
      <p className="muted">{t("meAnsweredLine", { count: answered, total })}</p>
      {q.question === undefined ? (
        <p className="glass qcard__done">{t("questionnaireDone")}</p>
      ) : (
        <QuestionCard
          question={q.question}
          total={total}
          draft={q.draft}
          saved={q.saved}
          saving={q.saving}
          problem={q.problem}
          previous={q.previous !== undefined}
          next={q.next !== undefined}
          wide={wide}
          onDraft={q.setDraft}
          onPrevious={q.goPrevious}
          onNext={q.goNext}
          onSave={() => void q.save()}
        />
      )}
      <AnswersFolded answers={oldestFirst} edit={q.edit} />
    </>
  );
}

function AnswersFolded({ answers, edit }: Readonly<{ answers: Answer[]; edit: AnswerEdit }>) {
  const t = useT();
  return (
    <details className="answers-folded glass">
      <summary>{t("answersToggle", { count: answers.length })}</summary>
      {answers.map((answer) =>
        edit.editingId === answer.id ? (
          <AnswerEditor key={answer.id} answer={answer} edit={edit} />
        ) : (
          <div key={answer.id} className="answers-folded__item">
            <b>{answer.question_text}</b>
            <div className="answers-folded__row">
              <span>{answer.text}</span>
              <button
                type="button"
                className="answers-folded__pencil"
                aria-label={t("editAnswerLabel")}
                onClick={() => edit.start(answer)}
              >
                ✏️
              </button>
            </div>
            {edit.savedId === answer.id ? (
              <output className="answers-folded__saved">{t("answerSaved")}</output>
            ) : null}
          </div>
        ),
      )}
    </details>
  );
}

/** One answer open for editing: its text in a box, with save and cancel. */
function AnswerEditor({ answer, edit }: Readonly<{ answer: Answer; edit: AnswerEdit }>) {
  const t = useT();
  return (
    <div className="answers-folded__item">
      <b>{answer.question_text}</b>
      <textarea
        className="answers-folded__edit"
        aria-label={t("answerEditField")}
        value={edit.draft}
        onChange={(event) => edit.setDraft(event.target.value)}
      />
      <div className="answers-folded__actions">
        <button
          type="button"
          className="cta"
          disabled={edit.saving || edit.draft.trim() === ""}
          onClick={() => void edit.save()}
        >
          {t("saveAnswer")}
        </button>
        <button type="button" className="ghost-button" onClick={edit.cancel}>
          {t("cancel")}
        </button>
      </div>
      {edit.problem === null ? null : (
        <p role="alert" className="notice">
          {t(edit.problem)}
        </p>
      )}
    </div>
  );
}
