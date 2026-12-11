// The questionnaire's order. Next and previous move through the questions not answered yet, in
// question order: an answered question is never the next one, and the list never shows it as the
// current one.

import type { Answer, Question, SavedAnswer } from "@/api/types";

/**
 * The answers with one edited: the saved text and time take the answer's place. The answer keeps its
 * id, its place in the list and its question, as the server keeps them too.
 */
export function replaceAnswerText(answers: readonly Answer[], saved: SavedAnswer): Answer[] {
  return answers.map((answer) =>
    answer.question_id === saved.question_id ? { ...answer, text: saved.text, answered_at: saved.answered_at } : answer,
  );
}

/** The orders (1 and up) of the questions not answered yet, oldest question first. */
export function unansweredOrders(questions: readonly Question[], answeredIds: ReadonlySet<number>): number[] {
  return questions
    .filter((question) => !answeredIds.has(question.id))
    .map((question) => question.order)
    .sort((a, b) => a - b);
}

/** The first unanswered order after the current one, or undefined when there is none. */
export function nextOrder(unanswered: readonly number[], current: number): number | undefined {
  return unanswered.find((order) => order > current);
}

/** The last unanswered order before the current one, or undefined when there is none. */
export function previousOrder(unanswered: readonly number[], current: number): number | undefined {
  return [...unanswered].reverse().find((order) => order < current);
}
