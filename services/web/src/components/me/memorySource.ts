// What one line of "מה Wingmate יודע עליי" shows about itself: a chip for where it came from, and the
// day. The sources are the ones the server sends (session-service app/memories.py). A source the app
// does not know gets no chip, only the day. An edited memory shows the correction and the day of it.

import type { Memory } from "@/api/types";
import type { Key } from "@/i18n/he";
import { WEEK_TIME_ZONE } from "@/lib/chat";

const CHIPS = new Map<string, Key>([
  ["from a conversation", "memorySourceConversation"],
  ["from you", "memorySourceUser"],
  ["edited by you", "memorySourceEdited"],
]);

const EDITED_BY_YOU = "edited by you";

const DAY = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "long", timeZone: WEEK_TIME_ZONE });

export type MemoryLine = {
  /** The chip's text key, or null when the source is unknown. */
  chip: Key | null;
  /** The day, in Hebrew, such as "7 בדצמבר". */
  date: string;
  /** The moment the day is taken from, for the time element. */
  dateTime: string;
};

/** The chip and the day of a memory. An edited memory's day is the day it was corrected. */
export function memoryLine(memory: Memory): MemoryLine {
  const edited = memory.source === EDITED_BY_YOU;
  const when = edited ? memory.updated_at : memory.created_at;
  return {
    chip: CHIPS.get(memory.source) ?? null,
    date: DAY.format(new Date(when)),
    dateTime: when,
  };
}
