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
  is_premium?: boolean;
  onboarding_done?: true;
};
