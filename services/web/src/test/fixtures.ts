// Test helpers. Synthetic data only: the persona is "Noa", with an example.com address.
// The network is never used: every test stubs fetch, and the stub answers only what it is told to.

import { vi } from "vitest";

import type { Budget, Me, Question, Terms } from "@/api/types";

export type Call = { method: string; path: string; body: unknown };
export type Answer = { status: number; json?: unknown };
/** A handler answers now, or later (a promise): the answer is the reply the app gets. */
export type Handler = (call: Call) => Answer | Promise<Answer>;

export function noa(overrides: Partial<Me> = {}): Me {
  return {
    id: "00000000-0000-4000-8000-000000000001",
    email: "noa@example.com",
    birth_year: 1995,
    consent_at: "2026-12-01T10:00:00Z",
    terms_version: "2026-12",
    address_form: "f",
    theme: "aurora",
    avatar: "orb",
    is_premium: false,
    reminder_consent: false,
    display_name: "נועה",
    onboarding_done: true,
    ...overrides,
  };
}

export const BUDGET: Budget = {
  minutes_left: 34,
  next_reset_at: "2026-12-10T00:00:00+02:00",
  active_part_id: null,
  week_closed: false,
  in_crisis: false,
  crisis_part_id: null,
};

export const TERMS: Terms = { version: "2026-12", text: "תנאים לדוגמה" };

/** Five required questions and one optional one, in the form asked for. */
export const QUESTIONS: Question[] = [
  { id: 1, order: 1, text: "שאלה ראשונה לדוגמה?", depth: "short", is_required: true },
  { id: 2, order: 2, text: "שאלה שנייה לדוגמה?", depth: "short", is_required: true },
  { id: 3, order: 3, text: "שאלה שלישית לדוגמה?", depth: "short", is_required: true },
  { id: 4, order: 4, text: "שאלה רביעית לדוגמה?", depth: "short", is_required: true },
  { id: 5, order: 5, text: "שאלה חמישית לדוגמה?", depth: "short", is_required: true },
  { id: 6, order: 6, text: "שאלה שישית לדוגמה?", depth: "short", is_required: false },
];

/** The answers every test gets unless it overrides them. */
export function defaultAnswer(call: Call, account: Me | null): Answer {
  const { method, path } = call;
  if (method === "GET" && path === "/me") {
    return account === null ? { status: 401, json: unauthorized() } : { status: 200, json: account };
  }
  if (method === "GET" && path === "/budget") return { status: 200, json: BUDGET };
  if (method === "GET" && path === "/terms") return { status: 200, json: TERMS };
  if (method === "GET" && path === "/questionnaire/questions") {
    return { status: 200, json: QUESTIONS };
  }
  return { status: 404, json: { error: { code: "not_found", message: "Not found", request_id: "r" } } };
}

export function unauthorized() {
  return { error: { code: "unauthorized", message: "Not signed in", request_id: "r" } };
}

/** The path a fetch call goes to, whatever form the input came in. */
function pathOf(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  if (input instanceof URL) return `${input.pathname}${input.search}`;
  return input.url;
}

/** Answers with no body: a 204, or a 202 that gives no json (the progress email's request). */
const EMPTY_STATUSES = new Set([202, 204]);

function toResponse(answer: Answer): Response {
  if (EMPTY_STATUSES.has(answer.status) && answer.json === undefined) {
    return new Response(null, { status: answer.status });
  }
  return new Response(JSON.stringify(answer.json ?? {}), {
    status: answer.status,
    headers: { "Content-Type": "application/json" },
  });
}

/**
 * Replaces fetch. `handler` answers each call; the calls are recorded and returned, so a test can
 * check what was sent (method, path and JSON body).
 */
export function stubFetch(handler: Handler): Call[] {
  const calls: Call[] = [];
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const call: Call = {
      method: init?.method ?? "GET",
      path: pathOf(input),
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    };
    calls.push(call);
    return Promise.resolve(handler(call)).then(toResponse);
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}
