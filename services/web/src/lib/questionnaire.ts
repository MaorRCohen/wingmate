// The questionnaire's order. Next and previous move through the questions not answered yet, in
// question order: an answered question is never the next one, and the list never shows it as the
// current one.

import type { Question } from "@/api/types";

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
