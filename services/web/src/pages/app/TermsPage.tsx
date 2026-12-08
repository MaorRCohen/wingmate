import { TermsBody } from "@/components/TermsBody";
import { useT } from "@/i18n/form";

export function TermsPage() {
  const t = useT();
  return (
    <>
      <h1 className="title" style={{ fontSize: 24 }}>
        {t("termsTitle")}
      </h1>
      <div className="glass">
        <TermsBody />
      </div>
    </>
  );
}
