import { useMutation } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { UsernameField } from "../components/Field";
import { explain } from "../errors";
import { PageTitle } from "../live/turns";

export function ForgotPasswordPage() {
  const request = useMutation({ mutationFn: api.requestPasswordReset });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    request.mutate(String(new FormData(event.currentTarget).get("username")).trim());
  }

  const title = request.isSuccess ? "Check your email" : "Reset your password";
  return (
    <div className="panel">
      <PageTitle text={title} />
      <h1>{title}</h1>
      {request.isSuccess ? (
        // The API will not say whether there is such an account, so nor can this.
        <p role="status">
          If {request.variables} has a verified address, a link is on its way there. It works once,
          for an hour.
        </p>
      ) : (
        <form onSubmit={submit}>
          <UsernameField hint="The link goes to the address you verified on your account." />
          {request.error && (
            <p role="alert" className="error">
              {explain(request.error, {})}
            </p>
          )}
          <button type="submit" disabled={request.isPending}>
            Email me a link
          </button>
        </form>
      )}
      <p>
        <Link to="/sign-in">Back to sign in</Link>
      </p>
    </div>
  );
}
