// A reply's text. A research marker becomes a 📖 button; a memory marker shows nothing, and a marker
// the reply has no card for is dropped.

import type { Citation } from "@/api/types";
import { useT } from "@/i18n/form";
import { researchFor, splitMarkers } from "@/lib/chat";

export function ReplyText({
  text,
  citations,
  openId,
  onToggle,
}: Readonly<{
  text: string;
  citations: readonly Citation[];
  openId: string | null;
  onToggle: (id: string) => void;
}>) {
  const t = useT();
  return (
    <>
      {splitMarkers(text).map((part, index) => {
        if (part.kind === "text") return <span key={index}>{part.value}</span>;
        const card = researchFor(citations, part.id);
        if (card === undefined) return null;
        return (
          <button
            key={index}
            type="button"
            className="cite-button"
            aria-label={t("researchSource")}
            aria-expanded={openId === card.id}
            onClick={() => onToggle(card.id)}
          >
            📖
          </button>
        );
      })}
    </>
  );
}
