// The calls the UI makes, one function per endpoint. Paths match services/session-service.

import { request } from "./client";
import type { Budget, Me, PreferencesPatch, Question, SignupBody, Terms } from "./types";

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
};
