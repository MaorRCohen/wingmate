import { describe, expect, it } from "vitest";

import type { Answer, Question } from "@/api/types";

import { nextOrder, previousOrder, replaceAnswerText, unansweredOrders } from "./questionnaire";

const questions: Question[] = [1, 2, 3, 4, 5].map((order) => ({
  id: order * 10,
  order,
  text: `שאלה ${order} לדוגמה?`,
  depth: "short",
  is_required: order <= 2,
}));

describe("the questionnaire's order", () => {
  it("lists the unanswered questions' orders, oldest question first", () => {
    const answered = new Set([20, 40]);

    expect(unansweredOrders(questions, answered)).toEqual([1, 3, 5]);
  });

  it("moves forward to the next unanswered question, never to an answered one", () => {
    expect(nextOrder([1, 3, 5], 1)).toBe(3);
    expect(nextOrder([1, 3, 5], 3)).toBe(5);
    expect(nextOrder([1, 3, 5], 5)).toBeUndefined();
  });

  it("moves back to the previous unanswered question", () => {
    expect(previousOrder([1, 3, 5], 5)).toBe(3);
    expect(previousOrder([1, 3, 5], 3)).toBe(1);
    expect(previousOrder([1, 3, 5], 1)).toBeUndefined();
  });

  it("works from a question that is itself answered (after a save)", () => {
    // Question 2 was just saved: the unanswered ones are 1, 3 and 5.
    expect(nextOrder([1, 3, 5], 2)).toBe(3);
    expect(previousOrder([1, 3, 5], 2)).toBe(1);
  });
});

describe("an edited answer", () => {
  const answers: Answer[] = [
    { id: 101, question_id: 1, question_text: "שאלה ראשונה?", text: "ישן", answered_at: "2026-12-01T10:00:00Z" },
    { id: 102, question_id: 2, question_text: "שאלה שנייה?", text: "גם ישן", answered_at: "2026-12-02T10:00:00Z" },
  ];

  it("takes the saved text and time, and keeps its place, id and question", () => {
    const next = replaceAnswerText(answers, {
      id: 102,
      question_id: 2,
      text: "חדש",
      answered_at: "2026-12-10T10:00:00Z",
    });

    expect(next[1]).toEqual({ ...answers[1], text: "חדש", answered_at: "2026-12-10T10:00:00Z" });
    expect(next[0]).toBe(answers[0]);
    expect(next).toHaveLength(2);
  });
});
