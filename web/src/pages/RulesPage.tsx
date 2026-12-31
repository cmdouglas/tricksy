import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, type RuleSet } from "../api";
import { Problem } from "../components/Problem";
import { explain } from "../errors";
import { kindNamed } from "../games";
import { useOffered } from "../games/offered";
import { PageTitle } from "../live/turns";
import { ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import { RulesSummary } from "../rules/RulesSummary";
import styles from "./RulesPage.module.css";

export function RulesPage() {
  const ruleSets = useQuery(ruleSetsQuery);
  const offered = useOffered();
  if (!ruleSets.data) return ruleSets.isError ? <Problem onRetry={ruleSets.refetch} /> : null;
  const all = ruleSets.data;
  return (
    <div className={styles.page}>
      <PageTitle text="House rules" />
      <h1>House rules</h1>
      <p>
        Choose any of these when you start a table. A table keeps the rules it started with, even if
        you change or delete them here.
      </p>
      {offered.map((kind) => (
        <SetsOf
          key={kind}
          kind={kind}
          title={offered.length > 1 ? kindNamed(kind)?.name : undefined}
          sets={all.filter((set) => set.kind === kind)}
        />
      ))}
    </div>
  );
}

/** One game's, under its name if there is more than one game. */
function SetsOf({
  kind,
  title,
  sets,
}: {
  kind: string;
  title: string | undefined;
  sets: RuleSet[];
}) {
  const own = sets.filter((set) => !set.prebuilt);
  return (
    <>
      {title && <h2 className={styles.game}>{title}</h2>}
      <Link to={`/rules/new?game=${kind}`} className="button">
        New rule set
      </Link>
      {own.length > 0 && (
        <section>
          <h2>Yours</h2>
          <ul className={styles.sets}>
            {own.map((set) => (
              <OwnSet key={set.rule_set_id} set={set} />
            ))}
          </ul>
        </section>
      )}
      <section>
        <h2>For everybody</h2>
        <ul className={styles.sets}>
          {sets
            .filter((set) => set.prebuilt)
            .map((set) => (
              <li key={set.rule_set_id}>
                <h3>{set.name}</h3>
                <RulesSummary of={set} />
                <div className={styles.actions}>
                  <CopyLink set={set} />
                </div>
              </li>
            ))}
        </ul>
      </section>
    </>
  );
}

function CopyLink({ set }: { set: RuleSet }) {
  return (
    <Link
      to={`/rules/new?from=${encodeURIComponent(set.rule_set_id)}`}
      className="button quiet"
      aria-label={`Copy ${set.name}`}
    >
      Copy
    </Link>
  );
}

function OwnSet({ set }: { set: RuleSet }) {
  const client = useQueryClient();
  const [asking, setAsking] = useState(false);
  const remove = useMutation({
    mutationFn: () => api.deleteRuleSet(set.rule_set_id),
    onSuccess: () => client.invalidateQueries({ queryKey: ruleSetsKey }),
  });
  return (
    <li>
      <h3>{set.name}</h3>
      <RulesSummary of={set} />
      {remove.error && (
        <p role="alert" className="error">
          {explain(remove.error, {})}
        </p>
      )}
      <div className={styles.actions}>
        {asking ? (
          <>
            <span>Delete {set.name}?</span>
            <button type="button" disabled={remove.isPending} onClick={() => remove.mutate()}>
              Yes, delete
            </button>
          </>
        ) : (
          <>
            <Link
              to={`/rules/${encodeURIComponent(set.rule_set_id)}`}
              className="button quiet"
              aria-label={`Change ${set.name}`}
            >
              Change
            </Link>
            <CopyLink set={set} />
          </>
        )}
        {/* One button for both, so that it keeps the focus, and pressing it twice deletes nothing. */}
        <button
          type="button"
          className="quiet"
          aria-label={asking ? `Keep ${set.name}` : `Delete ${set.name}`}
          onClick={() => setAsking(!asking)}
        >
          {asking ? "Keep it" : "Delete"}
        </button>
      </div>
    </li>
  );
}
