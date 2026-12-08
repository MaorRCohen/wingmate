// The talk tab, as a placeholder until the chat arrives (PR 3): the greeting, the minutes left this
// week (GET /budget), and the button that will open the conversation.

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { Orb } from "@/components/Orb";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { useSession } from "@/session/context";

/** The time-of-day greeting for an hour from 0 to 23 (Israel time is the phone's own clock). */
function greetingFor(hour: number): Key {
  if (hour >= 5 && hour < 11) return "greetingMorning";
  if (hour >= 11 && hour < 17) return "greetingNoon";
  if (hour >= 17 && hour < 21) return "greetingEvening";
  return "greetingNight";
}

export function TalkPage() {
  const t = useT();
  const { me } = useSession();
  const [greeting] = useState(() => greetingFor(new Date().getHours()));
  const [minutes, setMinutes] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    api
      .budget()
      .then((budget) => {
        if (active) setMinutes(budget.minutes_left);
      })
      .catch(() => {
        // Without the budget the line is left out; the screen still works.
      });
    return () => {
      active = false;
    };
  }, []);

  const name = me?.display_name;
  const addressed = name ? `, ${name}` : "";
  const greetingLine = `${t(greeting)}${addressed} 🤍`;

  return (
    <>
      <div>
        <h1 className="title" style={{ fontSize: 30 }}>
          {greetingLine}
        </h1>
        {minutes !== null ? (
          <p className="subtitle" style={{ marginTop: 6, textAlign: "start" }}>
            {minutes > 0 ? t("minutesLeft", { minutes }) : t("noMinutesLeft")}
          </p>
        ) : null}
      </div>
      <div className="grow-column">
        <Orb size={160} />
      </div>
      <button type="button" className="cta">
        {t("talkCta")}
      </button>
    </>
  );
}
