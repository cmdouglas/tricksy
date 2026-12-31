import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { api, type Contact } from "../api";
import { Field } from "../components/Field";
import { Problem } from "../components/Problem";
import { explain } from "../errors";
import { PageTitle } from "../live/turns";
import { contactsKey, contactsQuery } from "../session";
import styles from "./AccountPage.module.css";

const REASONS = {
  EMAIL_REFUSED:
    "The Tricks Parlor cannot send email to that address. Check that it is right, or ask whoever runs this site.",
  CONTACT_ALREADY_EXISTS: "You have already added that address.",
  TOO_MANY_CONTACTS: "That is as many addresses as you can have. Remove one first.",
};

/** One change to the player's addresses at a time, whichever it is. */
function useContactChange<Input>(act: (input: Input) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: act,
    // Even if it failed: an address is added before the email to it is refused.
    onSettled: () => client.invalidateQueries({ queryKey: contactsKey }),
  });
}

export function AccountPage() {
  const contacts = useQuery(contactsQuery);
  if (!contacts.data) return contacts.isError ? <Problem onRetry={contacts.refetch} /> : null;
  const emails = contacts.data.filter((contact) => contact.kind === "email");
  return (
    <div className={`panel ${styles.page}`}>
      <PageTitle text="Your email" />
      <h1>Your email</h1>
      <p>
        The Tricks Parlor writes to you when your turn has waited ten minutes, when you are invited
        to a table, and when you forget your password.
      </p>
      {emails.length > 0 && (
        <ul className={styles.addresses}>
          {emails.map((contact) => (
            <Address key={contact.address} contact={contact} />
          ))}
        </ul>
      )}
      <AddAddress />
    </div>
  );
}

function Address({ contact: { address, verified, notify } }: { contact: Contact }) {
  const send = useContactChange(() => api.sendVerification(address));
  const mute = useContactChange((on: boolean) => api.setContactNotify(address, on));
  const remove = useContactChange(() => api.removeContact(address));
  const busy = send.isPending || mute.isPending || remove.isPending;
  const error = send.error ?? mute.error ?? remove.error;
  return (
    <li>
      <strong>{address}</strong>
      {verified ? (
        <label className={styles.mute}>
          <input
            type="checkbox"
            checked={mute.isPending ? mute.variables : notify}
            disabled={busy}
            onChange={(event) => mute.mutate(event.target.checked)}
          />
          Email me about games
        </label>
      ) : (
        <span className={styles.note}>
          {send.isSuccess ? "Another link is on its way." : "Not verified yet."}
        </span>
      )}
      <span className={styles.actions}>
        {!verified && (
          <button type="button" className="quiet" disabled={busy} onClick={() => send.mutate()}>
            Send another link
          </button>
        )}
        <button
          type="button"
          className="quiet"
          aria-label={`Remove ${address}`}
          disabled={busy}
          onClick={() => remove.mutate()}
        >
          Remove
        </button>
      </span>
      {error && (
        <p role="alert" className="error">
          {explain(error, REASONS)}
        </p>
      )}
    </li>
  );
}

function AddAddress() {
  const add = useContactChange(async (address: string) => {
    await api.addContact(address);
    await api.sendVerification(address);
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const address = String(new FormData(form).get("address")).trim();
    add.mutate(address, { onSuccess: () => form.reset() });
  }

  return (
    <form onSubmit={submit}>
      <Field
        label="Add an address"
        name="address"
        type="email"
        autoComplete="email"
        maxLength={256}
      />
      {add.isSuccess && (
        <p role="status">A link is on its way to {add.variables}. Open it to verify the address.</p>
      )}
      {add.error && (
        <p role="alert" className="error">
          {explain(add.error, REASONS)}
        </p>
      )}
      <button type="submit" disabled={add.isPending}>
        Add
      </button>
    </form>
  );
}
