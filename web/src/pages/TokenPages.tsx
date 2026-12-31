/**
 * Where emailed links lead: `/verify-email#<token>` and `/reset-password#<token>`. A token works once,
 * and mail scanners open links, so opening a page never uses it. That takes a press.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent, ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { api } from "../api";
import { NewPasswordField } from "../components/Field";
import { explain } from "../errors";
import { PageTitle } from "../live/turns";
import { contactsKey, useSignedOut } from "../session";

const useToken = () => useLocation().hash.slice(1);

function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="panel">
      <PageTitle text={title} />
      <h1>{title}</h1>
      {children}
    </div>
  );
}

const Alert = ({ children }: { children: string }) => (
  <p role="alert" className="error">
    {children}
  </p>
);

export function VerifyEmailPage() {
  const token = useToken();
  const client = useQueryClient();
  const verify = useMutation({
    mutationFn: () => api.verifyContact(token),
    onSuccess: () => client.invalidateQueries({ queryKey: contactsKey }),
  });
  if (!token) return <BrokenLink />;
  if (verify.isSuccess)
    return (
      <Page title="Address verified">
        <p>The Tricks Parlor can now email you there.</p>
        <p>
          <Link to="/">Go to your games</Link>
        </p>
      </Page>
    );
  return (
    <Page title="Verify your address">
      <p>Press the button to let the Tricks Parlor send email to this address.</p>
      {verify.error && (
        <Alert>
          {explain(verify.error, {
            INVALID_VERIFICATION_TOKEN:
              "This link has expired or has already been used. Ask for another from your account.",
          })}
        </Alert>
      )}
      <button type="button" disabled={verify.isPending} onClick={() => verify.mutate()}>
        Verify address
      </button>
    </Page>
  );
}

export function ResetPasswordPage() {
  const token = useToken();
  const signedOut = useSignedOut();
  const reset = useMutation({
    mutationFn: (password: string) => api.resetPassword(token, password),
    // Every device was, and this may have been one of them.
    onSuccess: signedOut,
  });
  if (!token) return <BrokenLink />;
  if (reset.isSuccess)
    return (
      <Page title="Password changed">
        <p>You have been signed out everywhere. Sign in with your new password.</p>
        <p>
          <Link to="/sign-in">Sign in</Link>
        </p>
      </Page>
    );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    reset.mutate(String(new FormData(event.currentTarget).get("password")));
  }

  return (
    <Page title="Choose a new password">
      <form onSubmit={submit}>
        <NewPasswordField label="New password" />
        {reset.error && (
          <Alert>
            {explain(reset.error, {
              INVALID_RESET_TOKEN: "This link has expired or has already been used.",
            })}
          </Alert>
        )}
        <button type="submit" disabled={reset.isPending}>
          Change password
        </button>
      </form>
      <p>
        <Link to="/forgot-password">Ask for another link</Link>
      </p>
    </Page>
  );
}

function BrokenLink() {
  return (
    <Page title="This link is incomplete">
      <p>Open it again from the email, or copy all of it into the address bar.</p>
    </Page>
  );
}
