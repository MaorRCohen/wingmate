import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { useT } from "@/i18n/form";

type Loaded = { status: "loading" } | { status: "ready"; text: string } | { status: "error" };

/**
 * The terms text from GET /terms (public: it is read on signup too). A blank line in the text starts
 * a new paragraph; the lines inside a paragraph are line breaks. The text is read right to left.
 */
export function TermsBody() {
  const t = useT();
  const [loaded, setLoaded] = useState<Loaded>({ status: "loading" });

  useEffect(() => {
    let active = true;
    api
      .terms()
      .then((terms) => {
        if (active) setLoaded({ status: "ready", text: terms.text });
      })
      .catch(() => {
        if (active) setLoaded({ status: "error" });
      });
    return () => {
      active = false;
    };
  }, []);

  if (loaded.status === "loading") return <p className="dialog__text">{t("termsLoading")}</p>;
  if (loaded.status === "error") return <p className="notice">{t("termsError")}</p>;
  return (
    <>
      <div className="terms" dir="rtl">
        {loaded.text.split("\n\n").map((paragraph) => (
          <p key={paragraph} className="terms__paragraph">
            {paragraph}
          </p>
        ))}
      </div>
      <p className="terms__credit" dir="ltr">
        {t("termsCredit")}
      </p>
    </>
  );
}
