import type { FormEvent } from "react";
import { Link, useLocation } from "react-router";
import { Domino } from "../components/Domino";
import { Field, NewPasswordField, UsernameField } from "../components/Field";
import { explain } from "../errors";
import { PageTitle } from "../live/turns";
import { useSignIn } from "../session";
import styles from "./AuthPage.module.css";

const WORDS = {
  signIn: {
    title: "Sign in",
    submit: "Sign in",
    other: "New here?",
    otherLink: "Create an account",
    otherPath: "/register",
  },
  register: {
    title: "Create an account",
    submit: "Create account",
    other: "Already have an account?",
    otherLink: "Sign in",
    otherPath: "/sign-in",
  },
} as const;

const REASONS = {
  INVALID_CREDENTIALS: "That username and password do not match.",
  USERNAME_TAKEN: "Somebody already has that username.",
  TOO_MANY_DEVICES: "You are signed in on too many devices. Sign out on one of them first.",
};

export function AuthPage({ kind }: { kind: "register" | "signIn" }) {
  const signIn = useSignIn(kind);
  const words = WORDS[kind];
  const registering = kind === "register";
  const { state } = useLocation();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    signIn.mutate({
      username: String(form.get("username")),
      password: String(form.get("password")),
    });
  }

  return (
    <div className={styles.page}>
      <PageTitle text={words.title} />
      <div className={styles.pitch}>
        <div className={styles.tiles}>
          <Domino top={5} bottom={5} />
          <Domino top={4} bottom={2} />
          <Domino top={6} bottom={4} />
        </div>
        <p>Texas 42 with friends or bots, a move whenever you have a minute.</p>
      </div>
      <form className={`panel ${styles.form}`} onSubmit={submit}>
        <h1>{words.title}</h1>
        <UsernameField
          {...(registering && {
            pattern: "[A-Za-z0-9_.\\-]+",
            title: "Letters, numbers, dots, dashes and underscores",
            hint: "Other players see this. Letters, numbers, dots, dashes and underscores.",
          })}
        />
        {registering ? (
          <NewPasswordField label="Password" />
        ) : (
          <Field
            label="Password"
            name="password"
            type="password"
            autoComplete="current-password"
            maxLength={256}
          />
        )}
        {signIn.isError && (
          <p role="alert" className="error">
            {explain(signIn.error, REASONS)}
          </p>
        )}
        <button type="submit" disabled={signIn.isPending}>
          {words.submit}
        </button>
        <p>
          {words.other}{" "}
          <Link to={words.otherPath} state={state}>
            {words.otherLink}
          </Link>
        </p>
        {!registering && (
          <p>
            <Link to="/forgot-password">Forgot your password?</Link>
          </p>
        )}
      </form>
    </div>
  );
}
