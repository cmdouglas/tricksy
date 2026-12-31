import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { api, type RuleSet } from "../api";
import { Field } from "../components/Field";
import { Problem } from "../components/Problem";
import { explain } from "../errors";
import { DEFAULT_KIND, kindNamed, labelOf } from "../games";
import type { Kind } from "../games/kind";
import { PageTitle } from "../live/turns";
import { ruleChoicesQuery, ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import type { Draft } from "./NewGamePage";
import styles from "./RuleSetPage.module.css";

/** Changes the set in the path, or else starts a new one from the set that `?from=` names. */
export function RuleSetPage() {
  const { id } = useParams();
  const [search] = useSearchParams();
  const sets = useQuery(ruleSetsQuery);
  const from = id ?? search.get("from");
  const game = search.get("game") ?? DEFAULT_KIND;
  // The first is the default.
  const start = sets.data?.find((set) => (from ? set.rule_set_id === from : set.kind === game));
  const choices = useQuery({
    ...ruleChoicesQuery(start?.kind ?? game),
    enabled: start !== undefined,
  });
  if (!sets.data || (start && !choices.data)) {
    const failed = [sets, choices].filter((query) => query.isError);
    return failed.length > 0 ? (
      <Problem onRetry={() => failed.map((query) => query.refetch())} />
    ) : null;
  }

  const kind = start && kindNamed(start.kind);
  if (!kind) {
    return (
      <div className="panel">
        <PageTitle text="House rules" />
        <h1>No such rule set</h1>
        <p>It may have been deleted, or belong to somebody else.</p>
        <p>
          <Link to="/rules">Go to your house rules</Link>
        </p>
      </div>
    );
  }
  if (id && start.prebuilt) return <Navigate to={`/rules/new?from=${id}`} replace />;
  return (
    <RuleSetForm
      key={`${id} ${from}`}
      start={start}
      editing={id !== undefined}
      name={id ? start.name : from ? `Copy of ${start.name}`.slice(0, NAME_LENGTH) : ""}
      others={sets.data.filter((set) => set.kind === start.kind && set.rule_set_id !== id)}
      choices={choices.data}
      kind={kind}
    />
  );
}

const NAME_LENGTH = 64;

function RuleSetForm(props: {
  start: RuleSet;
  editing: boolean;
  name: string;
  others: RuleSet[];
  choices: unknown;
  kind: Kind;
}) {
  const { start, editing, others, choices, kind } = props;
  const [name, setName] = useState(props.name);
  const client = useQueryClient();
  const navigate = useNavigate();
  // Somebody who came from setting up a table goes back to it, with these rules chosen.
  const draft: Draft | undefined = useLocation().state?.draft;
  const save = useMutation({
    mutationFn: (given: unknown) =>
      editing
        ? api.replaceRuleSet(start.rule_set_id, name.trim(), given)
        : api.createRuleSet(start.kind, name.trim(), given),
    onSuccess: () => client.invalidateQueries({ queryKey: ruleSetsKey }),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(kind.readRules(new FormData(event.currentTarget), choices), {
      // Not called if they have already gone somewhere else.
      onSuccess: ({ rule_set_id: rules }) =>
        draft
          ? navigate("/games/new", { replace: true, state: { draft: { ...draft, rules } } })
          : navigate("/rules"),
    });
  }

  const label = labelOf(start.kind);
  const title = `${editing ? "Change a" : "New"} rule set${label ? ` for ${label}` : ""}`;
  const isTaken = others.some((set) => set.name.toLowerCase() === name.trim().toLowerCase());
  return (
    <div className={`panel ${styles.page}`}>
      <PageTitle text={title} />
      <h1>{title}</h1>
      <form onSubmit={submit}>
        <Field
          label="Name"
          name="name"
          hint={isTaken ? "There is already a rule set with this name." : undefined}
          value={name}
          onChange={(event) => setName(event.target.value)}
          // Something other than spaces.
          pattern=".*\S.*"
          maxLength={NAME_LENGTH}
          autoComplete="off"
        />
        <kind.RulesFields rules={start.house_rules} choices={choices} />
        {save.error && (
          <p role="alert" className="error">
            {explain(save.error, {
              RULE_SET_NOT_FOUND: "This rule set has been deleted, so it cannot be changed.",
            })}
          </p>
        )}
        <div className={styles.actions}>
          <button type="submit" disabled={save.isPending}>
            Save
          </button>
          {draft ? (
            <Link to="/games/new" replace state={{ draft }}>
              Cancel
            </Link>
          ) : (
            <Link to="/rules">Cancel</Link>
          )}
        </div>
      </form>
    </div>
  );
}
