// The app's frame: a side rail on desktop (1024px and up), a bottom tab bar on mobile. The red help
// button and the AI label are on every screen in here, and nowhere else. On desktop they sit at the
// foot of the rail; on mobile the help button is in the header and the label is above the tab bar.

import { NavLink, Outlet } from "react-router";

import { HelpButton } from "@/components/HelpButton";
import { World } from "@/components/World";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { useWideScreen } from "@/lib/layout";

const TABS: readonly { to: string; label: Key }[] = [
  { to: "/app/talk", label: "tabChat" },
  { to: "/app/me", label: "tabMe" },
  { to: "/app/journey", label: "tabJourney" },
  { to: "/app/settings", label: "tabSettings" },
];

export function AppShell() {
  const t = useT();
  const wide = useWideScreen();
  const tabs = (
    <ul className="tabs">
      {TABS.map((tab) => (
        <li key={tab.to}>
          <NavLink className="tab" to={tab.to}>
            {t(tab.label)}
          </NavLink>
        </li>
      ))}
    </ul>
  );

  return (
    <World>
      <div className="app">
        <aside className="rail">
          <p className="wordmark">{t("brand")}</p>
          <nav aria-label={t("mainNav")}>{tabs}</nav>
          {wide ? (
            <div className="rail__foot">
              <HelpButton />
              <p className="ai-note">{t("aiNotice")}</p>
            </div>
          ) : null}
        </aside>
        <div className="app__main">
          {wide ? null : (
            <header className="app__header">
              <p className="wordmark">{t("brand")}</p>
              <HelpButton />
            </header>
          )}
          <main className="app__content">
            <Outlet />
          </main>
          {wide ? null : <p className="ai-note">{t("aiNotice")}</p>}
        </div>
        <nav className="bottom-bar" aria-label={t("mainNav")}>
          {tabs}
        </nav>
      </div>
    </World>
  );
}
