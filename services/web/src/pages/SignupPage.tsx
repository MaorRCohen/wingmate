// Signup, two steps. Step 1 is how the persona will address the user (and the name, optional); step 2
// is the account. The first step's form choice is local until the account exists, so the greeting
// changes live as the user picks.

import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { api } from "@/api/endpoints";
import { errorKey } from "@/api/errors";
import type { SignupBody } from "@/api/types";
import { Dialog } from "@/components/Dialog";
import { BirthDateWheels } from "@/components/BirthDateWheels";
import { Orb } from "@/components/Orb";
import { PasswordField } from "@/components/PasswordField";
import { Pips } from "@/components/Pips";
import { TermsBody } from "@/components/TermsBody";
import { TextField } from "@/components/TextField";
import { World } from "@/components/World";
import { FormProvider } from "@/i18n/FormProvider";
import { useT } from "@/i18n/form";
import { FORMS, type Form, type Key } from "@/i18n/he";
import { isAtLeast18 } from "@/lib/age";
import { looksLikeEmail } from "@/lib/email";
import { useSession } from "@/session/context";

const FORM_KEYS: Record<Form, Key> = { f: "formFeminine", m: "formMasculine", p: "formPlural" };
const PASSWORD_MIN = 8;

type Step2Values = {
  email: string;
  password: string;
  birth: string;
  ageConfirmed: boolean;
  termsAccepted: boolean;
  reminders: boolean;
};

const EMPTY_STEP2: Step2Values = {
  email: "",
  password: "",
  birth: "",
  ageConfirmed: false,
  termsAccepted: false,
  reminders: false,
};

export function SignupPage() {
  const navigate = useNavigate();
  const { setMe } = useSession();
  const [step, setStep] = useState<1 | 2>(1);
  const [form, setForm] = useState<Form>("p");
  const [name, setName] = useState("");
  const [values, setValues] = useState<Step2Values>(EMPTY_STEP2);
  const [problem, setProblem] = useState<Key | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const check = validate(values, new Date());
    if (check !== null) {
      setProblem(check);
      return;
    }
    const trimmedName = name.trim();
    const body: SignupBody = {
      email: values.email.trim(),
      password: values.password,
      birth_date: values.birth,
      confirm_18: true,
      consent: true,
      reminder_consent: values.reminders,
      address_form: form,
      ...(trimmedName === "" ? {} : { display_name: trimmedName }),
    };
    setBusy(true);
    setProblem(null);
    try {
      const me = await api.signup(body);
      setMe(me);
      navigate("/welcome", { replace: true });
    } catch (error) {
      setProblem(errorKey(error, "signup"));
      setBusy(false);
    }
  }

  return (
    <FormProvider form={form}>
      <World>
        <form className={step === 1 ? "screen" : "screen screen--fixed"} onSubmit={submit} noValidate>
          {step === 1 ? (
            <StepOne
              form={form}
              name={name}
              onForm={setForm}
              onName={setName}
              onContinue={() => setStep(2)}
            />
          ) : (
            <StepTwo
              values={values}
              busy={busy}
              problem={problem}
              onBack={() => setStep(1)}
              onChange={(next) => setValues((current) => ({ ...current, ...next }))}
            />
          )}
        </form>
      </World>
    </FormProvider>
  );
}

function StepOne({
  form,
  name,
  onForm,
  onName,
  onContinue,
}: Readonly<{
  form: Form;
  name: string;
  onForm: (form: Form) => void;
  onName: (name: string) => void;
  onContinue: () => void;
}>) {
  const t = useT();
  return (
    <>
      <div className="topbar">
        <p className="wordmark">{t("brand")}</p>
        <Pips count={2} current={0} />
      </div>
      <Orb size={110} />
      <div>
        <h1 className="title" style={{ fontSize: 33, textAlign: "center" }}>
          {t("signupWelcome")}
        </h1>
        <p className="subtitle" style={{ marginTop: 6 }}>
          {t("signupAskForm")}
        </p>
      </div>
      <TextField
        label={t("nameLabel")}
        name="display_name"
        autoComplete="nickname"
        maxLength={40}
        value={name}
        onChange={(event) => onName(event.target.value)}
      />
      <fieldset className="chips">
        <legend className="sr-only">{t("signupAskForm")}</legend>
        {FORMS.map((option) => (
          <button
            key={option}
            type="button"
            className="chip"
            aria-pressed={option === form}
            onClick={() => onForm(option)}
          >
            {t(FORM_KEYS[option])}
          </button>
        ))}
      </fieldset>
      <button type="button" className="cta" onClick={onContinue}>
        {t("continue")}
      </button>
      <p className="link-row">
        {t("haveAccount")} · <Link to="/login" className="inline-link">{t("goLogin")}</Link>
      </p>
    </>
  );
}

function StepTwo({
  values,
  busy,
  problem,
  onBack,
  onChange,
}: Readonly<{
  values: Step2Values;
  busy: boolean;
  problem: Key | null;
  onBack: () => void;
  onChange: (next: Partial<Step2Values>) => void;
}>) {
  const t = useT();
  const [termsOpen, setTermsOpen] = useState(false);
  return (
    <>
      <div className="topbar">
        <button type="button" className="back" onClick={onBack}>
          {t("back")}
        </button>
        <Pips count={2} current={1} />
      </div>
      <h1 className="title" style={{ fontSize: 30, textAlign: "center" }}>
        {t("signupStepTitle")}
      </h1>
      <div
        className="glass"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 14,
          flex: 1,
          // On a short screen the fields scroll inside the card, so the button and the page stay put.
          minHeight: 0,
          overflowY: "auto",
        }}
      >
        <TextField
          label={t("emailLabel")}
          name="email"
          type="email"
          dir="ltr"
          autoComplete="email"
          inputMode="email"
          value={values.email}
          onChange={(event) => onChange({ email: event.target.value })}
        />
        <PasswordField
          label={t("passwordLabel")}
          name="new-password"
          dir="ltr"
          autoComplete="new-password"
          minLength={PASSWORD_MIN}
          value={values.password}
          onChange={(event) => onChange({ password: event.target.value })}
        />
        <BirthDateWheels value={values.birth} onChange={(birth) => onChange({ birth })} />
        <label className="check">
          <input
            type="checkbox"
            checked={values.ageConfirmed}
            onChange={(event) => onChange({ ageConfirmed: event.target.checked })}
          />
          <span className="check__box" aria-hidden="true" />
          <span>{t("ageConfirm")}</span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={values.termsAccepted}
            onChange={(event) => onChange({ termsAccepted: event.target.checked })}
          />
          <span className="check__box" aria-hidden="true" />
          <span>
            {t("agreeFirst")}{" "}
            <button type="button" className="inline-link" onClick={() => setTermsOpen(true)}>
              {t("terms")}
            </button>{" "}
            {t("andTo")}
            <button type="button" className="inline-link" onClick={() => setTermsOpen(true)}>
              {t("privacy")}
            </button>
          </span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={values.reminders}
            onChange={(event) => onChange({ reminders: event.target.checked })}
          />
          <span className="check__box" aria-hidden="true" />
          <span>{t("reminders")}</span>
        </label>
      </div>
      {problem !== null ? (
        <p role="alert" className="notice">
          {t(problem)}
        </p>
      ) : null}
      <button type="submit" className="cta" disabled={busy}>
        {t("start")}
      </button>
      <p className="ai-note">{t("signupCaution")}</p>
      {termsOpen ? (
        <Dialog titleId="terms-title" onClose={() => setTermsOpen(false)}>
          <h2 id="terms-title" className="dialog__title">
            {t("termsTitle")}
          </h2>
          <TermsBody />
          <div className="dialog__actions">
            <button type="button" className="ghost-button" onClick={() => setTermsOpen(false)}>
              {t("close")}
            </button>
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

/**
 * The first problem with step 2, as a dictionary key, or null when it can be sent. The 18+ check is
 * made here too, on the same rule as the server, so the sentence is specific; the server still decides.
 */
function validate(values: Step2Values, today: Date): Key | null {
  if (!looksLikeEmail(values.email)) return "errorEmail";
  if (values.password.length < PASSWORD_MIN) return "errorPasswordShort";
  if (values.birth === "") return "errorBirthDate";
  if (!isAtLeast18(values.birth, today)) return "errorTooYoung";
  if (!values.ageConfirmed) return "errorAge";
  if (!values.termsAccepted) return "errorTerms";
  return null;
}
