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
      {splitMarkers(text).map((part) => {
        if (part.kind === "text") return <span key={`text-${part.start}`}>{part.value}</span>;
        const card = researchFor(citations, part.id);
        if (card === undefined) return null;
        return (
          <button
            key={`cite-${part.start}`}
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
