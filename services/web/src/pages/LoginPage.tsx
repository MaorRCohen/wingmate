import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import { Orb } from "@/components/Orb";
import { PasswordField } from "@/components/PasswordField";
import { TextField } from "@/components/TextField";
import { World } from "@/components/World";
import { useT } from "@/i18n/form";
import type { Key } from "@/i18n/he";
import { useSession } from "@/session/context";
import { destinationFor } from "@/routing/destination";

export function LoginPage() {
  const t = useT();
  const navigate = useNavigate();
  const { setMe } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<Key | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      const me = await api.login(email.trim(), password);
      setMe(me);
      navigate(destinationFor(me), { replace: true });
    } catch (error) {
      setProblem(errorKey(error, "login"));
      setBusy(false);
    }
  }

  return (
    <World>
      <form className="screen" onSubmit={submit} noValidate>
        <div className="topbar">
          <p className="wordmark">{t("brand")}</p>
        </div>
        <Orb size={110} />
        <h1 className="title" style={{ fontSize: 33, textAlign: "center" }}>
          {t("loginTitle")}
        </h1>
        <div className="glass" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <TextField
            label={t("emailLabel")}
            name="email"
            type="email"
            dir="ltr"
            autoComplete="email"
            inputMode="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <PasswordField
            label={t("passwordPlain")}
            name="password"
            dir="ltr"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>
        {problem !== null ? (
          <p role="alert" className="notice">
            {t(problem)}
          </p>
        ) : null}
        <button type="submit" className="cta" disabled={busy}>
          {t("loginSubmit")}
        </button>
        <p className="link-row">
          {t("newHere")} · <Link to="/signup" className="inline-link">{t("signUpLink")}</Link>
        </p>
      </form>
    </World>
  );
}
