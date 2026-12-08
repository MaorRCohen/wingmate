// The "me" and "journey" tabs until their PRs: the title and "בקרוב" (soon), with the orb in the middle.

import { Orb } from "@/components/Orb";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

export function PlaceholderPage({ titleKey }: Readonly<{ titleKey: Key }>) {
  const t = useT();
  return (
    <>
      <h1 className="title" style={{ fontSize: 26 }}>
        {t(titleKey)}
      </h1>
      <div className="grow-column">
        <Orb size={160} />
        <p className="subtitle">{t("soon")}</p>
      </div>
    </>
  );
}
