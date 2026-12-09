// "אני לפני הכל": the questionnaire, or what the assistant knows about the user. The inner switch
// keeps its choice in the address (?view=memories), so a reload stays on the same part.

import { useSearchParams } from "react-router";

import { MemoriesView } from "@/components/me/MemoriesView";
import { QuestionnaireView } from "@/components/me/QuestionnaireView";
import { useT } from "@/i18n/form";

export function MePage() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const memories = params.get("view") === "memories";
  return (
    <>
      <h1 className="title" style={{ fontSize: 28 }}>
        {t("meTitle")}
      </h1>
      <fieldset className="segment me-switch">
        <legend className="sr-only">{t("meTitle")}</legend>
        <button
          type="button"
          aria-pressed={!memories}
          onClick={() => setParams({}, { replace: true })}
        >
          {t("meInnerQuestions")}
        </button>
        <button
          type="button"
          aria-pressed={memories}
          onClick={() => setParams({ view: "memories" }, { replace: true })}
        >
          {t("meInnerMemories")}
        </button>
      </fieldset>
      {memories ? <MemoriesView /> : <QuestionnaireView />}
    </>
  );
}
