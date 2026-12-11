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

/** The avatar the persona wears: the orb, or one of eleven animals in 3D (see components/avatar). */
export type AvatarId =
  | "orb"
  | "lion"
  | "lioness"
  | "dolphin"
  | "parrot"
  | "dog"
  | "cat"
  | "rabbit"
  | "owl"
  | "turtle"
  | "horse"
  | "penguin";

export type AnimalId = Exclude<AvatarId, "orb">;

export type Me = {
  id: string;
  email: string;
  birth_year: number;
  consent_at: string;
  terms_version: string;
  address_form: Form;
  theme: WorldId;
  avatar: AvatarId;
  is_premium: boolean;
  reminder_consent: boolean;
  display_name: string | null;
  onboarding_done: boolean;
};

/**
 * The week's budget (GET /budget). in_crisis: the week's latest part is in crisis, and only a check-in
 * clears it; crisis_part_id is that part, the one the check-in goes to.
 */
export type Budget = {
  minutes_left: number;
  next_reset_at: string;
  active_part_id: string | null;
  week_closed: boolean;
  in_crisis: boolean;
  crisis_part_id: string | null;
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
  avatar?: AvatarId;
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

/** One week in the history. minutes_used is the budget less the minutes left (as /budget counts). */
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

/** Whether the progress email may be asked for now (GET /me/progress-email): the talk weeks counted and still to go. */
export type ProgressEmail = {
  eligible: boolean;
  weeks_with_talks: number;
  weeks_needed: number;
};

/** One of the user's answers to the questionnaire, as GET /questionnaire lists it. */
export type Answer = {
  id: number;
  question_id: number;
  question_text: string;
  text: string;
  answered_at: string;
};

/** The questionnaire: how many are answered, the next one in order, and the answers in question order. */
export type Questionnaire = {
  answered_count: number;
  next_question: Question | null;
  can_skip: boolean;
  answers: Answer[];
};

/** The answer as POST /questionnaire/answers saved it. */
export type SavedAnswer = {
  id: number;
  question_id: number;
  text: string;
  answered_at: string;
};

/** One thing the assistant knows about the user, as the "מה Wingmate יודע עליי" view lists it. */
export type Memory = {
  key: string;
  kind: string;
  text: string;
  source: string;
  created_at: string;
  updated_at: string;
};

/** A feeling of the closed list: its id, its Hebrew label, and its group (hard, good or unclear). */
export type JourneyFeeling = {
  id: string;
  label: string;
  group: "hard" | "good" | "unclear";
};

/** The week's small real-world task, and how it went. */
export type JourneyTask = {
  text: string;
  status: "open" | "done" | "skipped";
};

/**
 * One week of the journey. feelings, topics and task are null when insight-service could not be
 * reached; otherwise a week with no summary yet has empty lists and no task.
 */
export type JourneyWeek = WeekSummary & {
  feelings: JourneyFeeling[] | null;
  topics: string[] | null;
  task: JourneyTask | null;
};

