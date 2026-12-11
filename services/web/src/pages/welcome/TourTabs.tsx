// Card 2: the four tabs. A bubble pops above the tab it describes; "הבא" moves to the next tab, and
// the last one says "הבנתי, ממשיכים".

import type { CSSProperties } from "react";

import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { minutesPhrase, WEEKLY_MINUTES } from "@/lib/chat";

const TABS: readonly { name: Key; sub: Key; cta: Key; tip: Key }[] = [
  { name: "tabChat", sub: "chatSub", cta: "chatCta", tip: "chatTip" },
  { name: "tabMe", sub: "meSub", cta: "meCta", tip: "meTip" },
  { name: "tabJourney", sub: "journeySub", cta: "journeyCta", tip: "journeyTip" },
  { name: "tabSettings", sub: "settingsSub", cta: "settingsCta", tip: "settingsTip" },
];

export function TourTabs({ tab, onNext }: Readonly<{ tab: number; onNext: () => void }>) {
  const t = useT();
  const current = TABS[tab];
  const bubbleStyle = {
    // The tail points at the middle of the active tab; tabs are equal and the bar spans the width.
    "--tail-at": `${((tab + 0.5) / TABS.length) * 100}%`,
  } as CSSProperties;

  return (
    <div className="grow-column">
      <h1 className="title" style={{ fontSize: 30, textAlign: "center" }}>
        {t("tourTabsTitle")}
      </h1>
      <div className="glass win">
        <p className="win__title">{t(current.name)}</p>
        <p className="subtitle">{t(current.sub, { minutes: minutesPhrase(t, WEEKLY_MINUTES) })}</p>
        <span className="cta cta--small">{t(current.cta)}</span>
      </div>
      <ol className="tabs">
        {TABS.map((item, index) => (
          <li key={item.name} className="tab-item">
            <span className="tab tab--static" aria-current={index === tab ? "step" : undefined}>
              {t(item.name)}
            </span>
          </li>
        ))}
      </ol>
      <div key={tab} className="bubble" style={bubbleStyle}>
        {t(current.tip)}
      </div>
      <button type="button" className="cta" onClick={onNext}>
        {tab === TABS.length - 1 ? t("gotIt") : t("next")}
      </button>
    </div>
  );
}
