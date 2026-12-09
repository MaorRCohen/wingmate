// The questionnaire's data and its one card: the question shown, the drafts, and the saves. Next and
// previous move through the unanswered questions only (see lib/questionnaire.ts).

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { Answer, Question } from "@/api/types";
import type { Key } from "@/i18n/he";
import { nextOrder, previousOrder, unansweredOrders } from "@/lib/questionnaire";

type State = {
  loading: boolean;
  failed: Key | null;
  questions: Question[];
  answers: Answer[];
  /** The order (1 and up) of the question on the card, or null when the card is done. */
  current: number | null;
  /** The text typed for each question not saved yet, by order. */
  drafts: Record<number, string>;
  saved: boolean;
  saving: boolean;
  problem: Key | null;
};

const INITIAL: State = {
  loading: true,
  failed: null,
  questions: [],
  answers: [],
  current: null,
  drafts: {},
  saved: false,
  saving: false,
  problem: null,
};

export function useQuestionnaire() {
  const [state, setState] = useState<State>(INITIAL);

  useEffect(() => {
    let active = true;
    Promise.all([api.questions(), api.questionnaire()])
      .then(([questions, data]) => {
        if (active) setState((s) => ({ ...s, loading: false, questions, answers: data.answers }));
      })
      .catch((error: unknown) => {
        if (active) setState((s) => ({ ...s, loading: false, failed: errorKey(error, "other") }));
      });
    return () => {
      active = false;
    };
  }, []);

  const answeredIds = new Set(state.answers.map((answer) => answer.question_id));
  const unanswered = unansweredOrders(state.questions, answeredIds);
  const order = state.current ?? unanswered[0] ?? null;
  const question = state.questions.find((item) => item.order === order);

  function move(to: number | undefined) {
    if (to === undefined) return;
    setState((s) => ({ ...s, current: to, saved: false, problem: null }));
  }

  function setDraft(text: string) {
    if (order === null) return;
    setState((s) => ({ ...s, drafts: { ...s.drafts, [order]: text }, saved: false, problem: null }));
  }

  async function save() {
    const text = (state.drafts[order ?? 0] ?? "").trim();
    if (order === null || question === undefined || text === "") return;
    setState((s) => ({ ...s, saving: true, problem: null }));
    try {
      const saved = await api.saveAnswer(question.id, text);
      const answer: Answer = {
        id: saved.id,
        question_id: saved.question_id,
        question_text: question.text,
        text: saved.text,
        answered_at: saved.answered_at,
      };
      setState((s) => {
        const answers = [...s.answers, answer];
        const left = unansweredOrders(s.questions, new Set(answers.map((item) => item.question_id)));
        const following = nextOrder(left, order) ?? previousOrder(left, order) ?? null;
        const drafts = { ...s.drafts };
        delete drafts[order];
        return { ...s, answers, current: following, drafts, saved: true, saving: false };
      });
    } catch (error: unknown) {
      setState((s) => ({ ...s, saving: false, problem: errorKey(error, "other") }));
    }
  }

  return {
    loading: state.loading,
    failed: state.failed,
    questions: state.questions,
    answers: state.answers,
    order,
    question,
    draft: state.drafts[order ?? 0] ?? "",
    saved: state.saved,
    saving: state.saving,
    problem: state.problem,
    previous: order === null ? undefined : previousOrder(unanswered, order),
    next: order === null ? undefined : nextOrder(unanswered, order),
    goPrevious: () => move(order === null ? undefined : previousOrder(unanswered, order)),
    goNext: () => move(order === null ? undefined : nextOrder(unanswered, order)),
    setDraft,
    save,
  };
}
