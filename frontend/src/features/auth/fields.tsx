// The parts the sign-in forms are made of.
import type { ReactNode } from "react";
import type { UseFormRegisterReturn } from "react-hook-form";

import styles from "./fields.module.css";

interface TextFieldProps {
  label: string;
  registration: UseFormRegisterReturn;
  type?: "email" | "password" | "text";
  autoComplete: string;
  /** The keyboard a phone shows, where the type alone does not say. */
  inputMode?: "numeric" | undefined;
  /** The field the screen starts in. */
  startHere?: boolean;
  error?: string | undefined;
}

export function TextField({
  label,
  registration,
  type = "text",
  autoComplete,
  inputMode,
  startHere = false,
  error,
}: TextFieldProps) {
  return (
    <label className={styles.label}>
      {label}
      <input
        className={styles.input}
        type={type}
        autoComplete={autoComplete}
        inputMode={inputMode}
        // The first field of a sign-in screen.
        // eslint-disable-next-line jsx-a11y-x/no-autofocus
        autoFocus={startHere}
        aria-invalid={error ? true : undefined}
        {...registration}
      />
      {error && (
        <span className={styles.fieldError} role="alert">
          {error}
        </span>
      )}
    </label>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className={styles.notice} role="status">
      {children}
    </p>
  );
}

export function SubmitButton({ pending, children }: { pending: boolean; children: ReactNode }) {
  return (
    <button type="submit" className={styles.button} disabled={pending} aria-busy={pending}>
      {children}
    </button>
  );
}

export function SwitchLine({ children }: { children: ReactNode }) {
  return <p className={styles.switchLine}>{children}</p>;
}

/** Another way on, under the form's own button. */
export function QuietButton({
  children,
  onClick,
  disabled,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button type="button" className={styles.quiet} onClick={onClick} disabled={disabled}>
      {children}
    </button>
  );
}

export function Stack({ children, onSubmit }: { children: ReactNode; onSubmit: () => void }) {
  return (
    <form
      className={styles.stack}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      {children}
    </form>
  );
}

export function CheckField({
  label,
  registration,
  error,
}: {
  label: string;
  registration: UseFormRegisterReturn;
  error?: string | undefined;
}) {
  return (
    <>
      <label className={styles.check}>
        <input type="checkbox" aria-invalid={error ? true : undefined} {...registration} />
        <span>{label}</span>
      </label>
      {error && (
        <span className={styles.fieldError} role="alert">
          {error}
        </span>
      )}
    </>
  );
}
