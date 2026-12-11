// The calls the UI makes, one function per endpoint. Paths match services/session-service.

import { request } from "./client";
import type {
  Budget,
  ChatOut,
  CheckIn,
  JourneyWeek,
  Me,
  Memory,
  Part,
  PreferencesPatch,
  ProgressEmail,
  Question,
  Questionnaire,
  SavedAnswer,
  SignupBody,
  Terms,
  WeekConversation,
  WeekSummary,
} from "./types";

export const api = {
  me: () => request<Me>("/me"),
  signup: (body: SignupBody) => request<Me>("/auth/signup", { method: "POST", body }),
  login: (email: string, password: string) =>
    request<Me>("/auth/login", { method: "POST", body: { email, password } }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  patchPreferences: (fields: PreferencesPatch) =>
    request<Me>("/me/preferences", { method: "PATCH", body: fields }),
  setReminders: (reminders: boolean) =>
    request<{ reminders: boolean }>("/me/email-preferences", {
      method: "PATCH",
      body: { reminders },
    }),
  deleteAccount: (password: string) => request<void>("/me", { method: "DELETE", body: { password } }),
  budget: () => request<Budget>("/budget"),
  terms: () => request<Terms>("/terms"),
  questions: () => request<Question[]>("/questionnaire/questions"),
  startPart: () => request<Part>("/parts", { method: "POST" }),
  pausePart: (partId: string) => request<Part>(`/parts/${partId}/pause`, { method: "POST" }),
  chat: (partId: string, message: string) =>
    request<ChatOut>("/chat", { method: "POST", body: { part_id: partId, message } }),
  checkIn: (partId: string, score: number) =>
    request<CheckIn>("/safety/check-in", { method: "POST", body: { part_id: partId, score } }),
  historyWeeks: () => request<WeekSummary[]>("/history/weeks"),
  historyWeek: (weekId: string) => request<WeekConversation>(`/history/weeks/${weekId}`),
  deleteWeek: (weekId: string) => request<void>(`/history/weeks/${weekId}`, { method: "DELETE" }),
  journey: () => request<JourneyWeek[]>("/journey"),
  progressEmail: () => request<ProgressEmail>("/me/progress-email"),
  requestProgressEmail: () => request<void>("/me/progress-email", { method: "POST" }),
  questionnaire: () => request<Questionnaire>("/questionnaire"),
  saveAnswer: (questionId: number, text: string) =>
    request<SavedAnswer>("/questionnaire/answers", {
      method: "POST",
      body: { question_id: questionId, text },
    }),
  memories: () => request<Memory[]>("/memories"),
  editMemory: (key: string, text: string) =>
    request<Memory>(`/memories/${encodeURIComponent(key)}`, { method: "PATCH", body: { text } }),
  deleteMemory: (key: string) =>
    request<void>(`/memories/${encodeURIComponent(key)}`, { method: "DELETE" }),
};
