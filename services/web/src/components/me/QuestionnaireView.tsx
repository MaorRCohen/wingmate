// The questionnaire: one question at a time, and under it the answers given so far, folded away.

import { useWideScreen } from "@/lib/layout";
import { useT } from "@/i18n/form";
import type { Answer } from "@/api/types";

import { QuestionCard } from "./QuestionCard";
import { useQuestionnaire } from "./useQuestionnaire";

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
      <AnswersFolded answers={oldestFirst} />
    </>
  );
}

function AnswersFolded({ answers }: Readonly<{ answers: Answer[] }>) {
  const t = useT();
  return (
    <details className="answers-folded glass">
      <summary>{t("answersToggle", { count: answers.length })}</summary>
      {answers.map((answer) => (
        <div key={answer.id} className="answers-folded__item">
          <b>{answer.question_text}</b>
          <span>{answer.text}</span>
        </div>
      ))}
    </details>
  );
}
