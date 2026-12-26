import { type FormEvent, useId } from "react";
import { Link, useLocation } from "react-router";
import { ApiError } from "../api";
import { Domino } from "../components/Domino";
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

export function AuthPage({ kind }: { kind: "register" | "signIn" }) {
  const signIn = useSignIn(kind);
  const words = WORDS[kind];
  const registering = kind === "register";
  const { state } = useLocation();
  const id = useId();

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
        <div className="field">
          <label htmlFor={`${id}-username`}>Username</label>
          <input
            id={`${id}-username`}
            name="username"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            maxLength={32}
            {...(registering && {
              pattern: "[A-Za-z0-9_.\\-]+",
              title: "Letters, numbers, dots, dashes and underscores",
              "aria-describedby": `${id}-username-hint`,
            })}
          />
          {registering && (
            <small id={`${id}-username-hint`}>
              Other players see this. Letters, numbers, dots, dashes and underscores.
            </small>
          )}
        </div>
        <div className="field">
          <label htmlFor={`${id}-password`}>Password</label>
          <input
            id={`${id}-password`}
            name="password"
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            required
            maxLength={256}
            {...(registering && { minLength: 8, "aria-describedby": `${id}-password-hint` })}
          />
          {registering && <small id={`${id}-password-hint`}>At least 8 characters.</small>}
        </div>
        {signIn.isError && (
          <p role="alert" className="error">
            {explain(signIn.error)}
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
      </form>
    </div>
  );
}

function explain(error: Error): string {
  if (!(error instanceof ApiError) || error.status >= 500)
    return "Cannot reach the server. Try again in a moment.";
  switch (error.code) {
    case "INVALID_CREDENTIALS":
      return "That username and password do not match.";
    case "USERNAME_TAKEN":
      return "Somebody already has that username.";
    case "TOO_MANY_DEVICES":
      return "You are signed in on too many devices. Sign out on one of them first.";
    default:
      return error.message;
  }
}
