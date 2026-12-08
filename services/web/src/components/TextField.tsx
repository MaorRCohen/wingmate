import { useId, type InputHTMLAttributes } from "react";

/** A text input with a visible, programmatically linked label. Errors are read out with the field. */
export function TextField({
  label,
  error,
  ...input
}: Readonly<InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }>) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <div>
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <input
        {...input}
        id={id}
        className="field"
        aria-invalid={error ? "true" : undefined}
        aria-describedby={error ? errorId : undefined}
      />
      {error ? (
        <p id={errorId} className="notice">
          {error}
        </p>
      ) : null}
    </div>
  );
}
