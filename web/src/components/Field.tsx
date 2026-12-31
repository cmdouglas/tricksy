import { type ComponentProps, useId } from "react";

interface Props extends ComponentProps<"input"> {
  label: string;
  hint?: string | undefined;
}

export function Field({ label, hint, ...input }: Props) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint && `${id}-hint`} required {...input} />
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}

export function UsernameField(props: Partial<Props>) {
  return (
    <Field
      label="Username"
      name="username"
      autoComplete="username"
      autoCapitalize="none"
      spellCheck={false}
      maxLength={32}
      {...props}
    />
  );
}

/** For choosing a password. Signing in must accept whatever was chosen before. */
export function NewPasswordField({ label }: { label: string }) {
  return (
    <Field
      label={label}
      hint="At least 8 characters."
      name="password"
      type="password"
      autoComplete="new-password"
      minLength={8}
      maxLength={256}
    />
  );
}

export function Select(props: {
  label: string;
  name: string;
  options: Record<string, string>;
  value: string;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{props.label}</label>
      <select id={id} name={props.name} defaultValue={props.value}>
        {Object.entries(props.options).map(([value, text]) => (
          <option key={value} value={value}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}
