import { useEffect, useState } from "react";

import { api } from "@/api/endpoints";
import { useT } from "@/i18n/form";

type Loaded = { status: "loading" } | { status: "ready"; text: string } | { status: "error" };

/** The terms text from GET /terms (public: it is read on signup too). */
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
  return <p className="dialog__text">{loaded.text}</p>;
}
