// The tutorial after signup: three cards, each with "דלג" (skip). Finishing or skipping saves
// onboarding_done, so the tutorial opens once. Card 3 lists the five required questions; a click
// opens them in the settings-to-questionnaire page (/app/me, the questionnaire arrives in PR 4).

import { startTransition, useState } from "react";
import { useNavigate } from "react-router";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import { Orb } from "@/components/Orb";
import { Pips } from "@/components/Pips";
import { World } from "@/components/World";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { useSession } from "@/session/context";

import { TourQuestions } from "./TourQuestions";
import { TourTabs } from "./TourTabs";

type Card = 0 | 1 | 2;

export function WelcomePage() {
  const t = useT();
  const navigate = useNavigate();
  const { setMe } = useSession();
  const [card, setCard] = useState<Card>(0);
  const [tab, setTab] = useState(0);
  const [problem, setProblem] = useState<Key | null>(null);
  const [busy, setBusy] = useState(false);

  async function finish(destination: string) {
    setBusy(true);
    setProblem(null);
    try {
      const me = await api.patchPreferences({ onboarding_done: true });
      // One commit for the finished account and the new address. The router's navigate is a
      // transition, so a plain setMe would commit first: the tutorial guard would see the finished
      // account still on /welcome and redirect to /app/talk, overriding this navigate.
      startTransition(() => {
        setMe(me);
        navigate(destination, { replace: true });
      });
    } catch (error) {
      setProblem(errorKey(error, "other"));
      setBusy(false);
    }
  }

  function next() {
    if (card === 0) {
      setCard(1);
    } else if (card === 1) {
      if (tab < 3) {
        setTab(tab + 1);
      } else {
        setCard(2);
      }
    }
  }

  return (
    <World>
      <div className="screen">
        <div className="topbar">
          <button type="button" className="skip" disabled={busy} onClick={() => finish("/app/talk")}>
            {t("skip")}
          </button>
          <Pips count={3} current={card} />
        </div>

        {card === 0 ? (
          <div className="grow-column">
            <Orb size={190} />
            <h1 className="title" style={{ fontSize: 38, textAlign: "center" }}>
              {t("tourIntroTitle")}
            </h1>
            <p className="body-text" style={{ fontSize: 22, lineHeight: 1.7 }}>
              {t("tourIntroBody")}
            </p>
            <button type="button" className="cta" onClick={next}>
              {t("next")}
            </button>
          </div>
        ) : null}

        {card === 1 ? <TourTabs tab={tab} onNext={next} /> : null}

        {card === 2 ? (
          <TourQuestions busy={busy} onOpen={() => finish("/app/me")} />
        ) : null}

        {problem !== null ? (
          <p role="alert" className="notice">
            {t(problem)}
          </p>
        ) : null}
      </div>
    </World>
  );
}
