// The card a 📖 opens under a reply: the research behind the sentence, and the way to the original.

import { useEffect, useRef } from "react";

import type { ResearchCitation } from "@/api/types";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";

const EVIDENCE: Record<ResearchCitation["evidence_level"], Key> = {
  high: "evidenceHigh",
  medium: "evidenceMedium",
  low: "evidenceLow",
};

export function ResearchCard({
  card,
  onClose,
}: Readonly<{ card: ResearchCitation; onClose: () => void }>) {
  const t = useT();
  const region = useRef<HTMLElement>(null);

  // The card opens under the reply: focus moves into it, so a keyboard user can read it, and Escape
  // inside it closes it. The listener belongs to the card's own element, not to the page.
  useEffect(() => {
    const element = region.current;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };
    element?.focus();
    element?.addEventListener("keydown", onKey);
    return () => element?.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <section ref={region} tabIndex={-1} className="research-card" aria-label={t("researchSource")}>
      <div className="research-card__head">
        <h3 className="research-card__title">{card.title}</h3>
        <button type="button" className="research-card__close" aria-label={t("close")} onClick={onClose}>
          ✕
        </button>
      </div>
      <span className="evidence-tag">{t(EVIDENCE[card.evidence_level])}</span>
      <p className="research-card__excerpt">{card.excerpt}</p>
      {card.url !== null ? (
        <a className="research-card__link" href={card.url} target="_blank" rel="noopener noreferrer">
          {t("researchLink")}
          <span className="sr-only">{t("newTab")}</span>
        </a>
      ) : null}
    </section>
  );
}
