// Card 3: the five required questions, in the user's own address form (GET /questionnaire/questions
// relays knowledge-service). A click opens the questionnaire, which is the next PR's screen.

import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import type { Question } from "@/api/types";
import { useT } from "@/i18n/form";

type Loaded =
  | { status: "loading" }
  | { status: "ready"; questions: Question[] }
  | { status: "error" };

export function TourQuestions({ busy, onOpen }: Readonly<{ busy: boolean; onOpen: () => void }>) {
  const t = useT();
  const [loaded, setLoaded] = useState<Loaded>({ status: "loading" });

  useEffect(() => {
    let active = true;
    api
      .questions()
      .then((questions) => {
        if (active) {
          setLoaded({
            status: "ready",
            questions: questions.filter((question) => question.is_required),
          });
        }
      })
      .catch(() => {
        if (active) setLoaded({ status: "error" });
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="grow-column">
      <div>
        <h1 className="title" style={{ fontSize: 26, textAlign: "center" }}>
          {t("tourQuestionsTitle")}
        </h1>
        <p className="subtitle" style={{ marginTop: 6 }}>
          {t("tourQuestionsSub")}
        </p>
      </div>
      {loaded.status === "loading" ? <p className="subtitle">{t("tourQuestionsLoading")}</p> : null}
      {loaded.status === "error" ? <p className="notice">{t("tourQuestionsError")}</p> : null}
      {loaded.status === "ready" ? (
        <ul className="questions">
          {loaded.questions.map((question) => (
            <li key={question.id}>
              <button type="button" className="question" disabled={busy} onClick={onOpen}>
                {question.text}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="tiny">{t("tourQuestionsSeen")}</p>
    </div>
  );
}
