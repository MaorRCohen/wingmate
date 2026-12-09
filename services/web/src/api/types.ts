// The API's response shapes, as session-service sends them. Only the fields the UI uses are typed
// where the server sends more; the server never sends the password hash.

import type { Form } from "../i18n/he";

export type WorldId =
  | "aurora"
  | "holographic"
  | "bioluminescent"
  | "pearl_pink"
  | "lilac_nebula"
  | "sky_glass";

export type Me = {
  id: string;
  email: string;
  birth_year: number;
  consent_at: string;
  terms_version: string;
  address_form: Form;
  theme: WorldId;
  avatar: string;
  is_premium: boolean;
  reminder_consent: boolean;
  display_name: string | null;
  onboarding_done: boolean;
};

export type Budget = {
  minutes_left: number;
  next_reset_at: string;
  active_part_id: string | null;
  week_closed: boolean;
};

export type Question = {
  id: number;
  order: number;
  text: string;
  depth: "short" | "deeper";
  is_required: boolean;
};

export type Terms = {
  version: string;
  text: string;
};

export type SignupBody = {
  email: string;
  password: string;
  birth_date: string;
  confirm_18: true;
  consent: true;
  reminder_consent: boolean;
  address_form: Form;
  display_name?: string;
};

export type PreferencesPatch = {
  display_name?: string | null;
  address_form?: Form;
  theme?: WorldId;
  onboarding_done?: true;
};

/** A research source the reply cites. `id` is the label the reply uses, such as R1. */
export type ResearchCitation = {
  id: string;
  kind: "research";
  title: string;
  url: string | null;
  evidence_level: "high" | "medium" | "low";
  excerpt: string;
};

/** A memory the reply cites. `id` is the label the reply uses, such as M1. */
export type MemoryCitation = {
  id: string;
  kind: "memory";
  text: string;
  date: string;
};

export type Citation = ResearchCitation | MemoryCitation;

/** A session part: one sitting inside the week. */
export type Part = {
  id: string;
  status: "active" | "paused" | "closed";
  started_at: string;
  ended_at: string | null;
};

/** The reply to a message. `time_notice` is set once a week; `week_end_message` only when the week ends. */
export type ChatReply = {
  type: "reply";
  text: string;
  show_discreet_line: boolean;
  minutes_left: number;
  week_closed: boolean;
  citations: Citation[];
  week_end_message: string | null;
  time_notice: { text: string; premium_link: string | null } | null;
};

/** The fixed stop text. The UI shows its own stop screen; this text is what the history keeps. */
export type ChatStop = {
  type: "stop";
  text: string;
};

export type ChatOut = ChatReply | ChatStop;

export type CheckInBand = "help" | "careful" | "normal";

export type CheckIn = {
  band: CheckInBand;
  message: string | null;
};

/** One week in the history. minutes_used is rounded down. */
export type WeekSummary = {
  week_id: string;
  starts_on: string;
  minutes_used: number;
  parts: number;
};

export type HistoryMessage = {
  role: "user" | "assistant";
  text: string;
  created_at: string;
  citations: Citation[];
};

export type WeekConversation = {
  messages: HistoryMessage[];
};
