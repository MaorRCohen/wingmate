import { useEffect, useId, useRef, useState, type InputHTMLAttributes } from "react";

import { useT } from "@/i18n/form";

/**
 * A password input with a show/hide button on its left end. It starts hidden, and it is hidden again
 * whenever its form is submitted, whatever the outcome. The button's label says what a press does.
 */
export function PasswordField({
  label,
  ...input
}: Readonly<Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: string }>) {
  const t = useT();
  const id = useId();
  const [visible, setVisible] = useState(false);
  const field = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const form = field.current?.form;
    const hide = () => setVisible(false);
    form?.addEventListener("submit", hide);
    return () => form?.removeEventListener("submit", hide);
  }, []);

  return (
    <div>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <div className="field-wrap">
        <input
          {...input}
          ref={field}
          id={id}
          type={visible ? "text" : "password"}
          className="field field--eye"
        />
        <button
          type="button"
          className="field-eye"
          aria-label={visible ? t("hidePassword") : t("showPassword")}
          aria-pressed={visible}
          aria-controls={id}
          onClick={() => setVisible((current) => !current)}
        >
          <EyeIcon open={visible} />
        </button>
      </div>
    </div>
  );
}

/** An eye, with a slash across it while the password is shown. Decorative: the button has the name. */
function EyeIcon({ open }: Readonly<{ open: boolean }>) {
  return (
    <svg
      aria-hidden="true"
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
      {open ? <path d="M3 3l18 18" /> : null}
    </svg>
  );
}
