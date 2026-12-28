import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useId, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { api, type ContractChoice, type HouseRules, type RuleChoices, type RuleSet } from "../api";
import { Field } from "../components/Field";
import { Problem } from "../components/Problem";
import { explain } from "../errors";
import { PageTitle } from "../live/turns";
import { ruleChoicesQuery, ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import { CONTRACT_HELP, contractTitle, DECLARED_LEADS, DOUBLES, optionLabel } from "../rules/words";
import type { Draft } from "./NewGamePage";
import styles from "./RuleSetPage.module.css";

/** Changes the set in the path, or else starts a new one from the set that `?from=` names. */
export function RuleSetPage() {
  const { id } = useParams();
  const [search] = useSearchParams();
  const sets = useQuery(ruleSetsQuery);
  const choices = useQuery(ruleChoicesQuery);
  if (!sets.data || !choices.data) {
    const failed = [sets, choices].filter((query) => query.isError);
    return failed.length > 0 ? (
      <Problem onRetry={() => failed.map((query) => query.refetch())} />
    ) : null;
  }

  const from = id ?? search.get("from");
  // The first is the default.
  const start = from ? sets.data.find((set) => set.rule_set_id === from) : sets.data[0];
  if (!start) {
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
      others={sets.data.filter((set) => set.rule_set_id !== id)}
      choices={choices.data}
    />
  );
}

const NAME_LENGTH = 64;

/** An option's field. No contract's name has a dot in it. */
const optionField = (contract: string, option: string) => `${contract}.${option}`;

function readRules(form: FormData, { contracts }: RuleChoices): HouseRules {
  const enabled = contracts.filter((it) => it.required || form.has(it.name));
  const changed = enabled.map(({ name, options }) => {
    const values = Object.entries(options)
      .map(([key, limits]) => [key, Number(form.get(optionField(name, key))), limits.default])
      .filter(([, value, usual]) => value !== usual);
    return [name, Object.fromEntries(values)] as const;
  });
  return {
    enabled_contracts: enabled.map((it) => it.name),
    contract_options: Object.fromEntries(
      changed.filter(([, options]) => Object.keys(options).length > 0),
    ),
    doubles_are_own_suit: form.get("doubles") === "own",
    allow_declared_lead: form.get("lead") as HouseRules["allow_declared_lead"],
    marks_to_win: Number(form.get("marks_to_win")),
  };
}

function RuleSetForm(props: {
  start: RuleSet;
  editing: boolean;
  name: string;
  others: RuleSet[];
  choices: RuleChoices;
}) {
  const { start, editing, others, choices } = props;
  const rules = start.house_rules;
  const [name, setName] = useState(props.name);
  const client = useQueryClient();
  const navigate = useNavigate();
  // Somebody who came from setting up a table goes back to it, with these rules chosen.
  const draft: Draft | undefined = useLocation().state?.draft;
  const save = useMutation({
    mutationFn: (given: HouseRules) =>
      editing
        ? api.replaceRuleSet(start.rule_set_id, name.trim(), given)
        : api.createRuleSet(name.trim(), given),
    onSuccess: () => client.invalidateQueries({ queryKey: ruleSetsKey }),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(readRules(new FormData(event.currentTarget), choices), {
      // Not called if they have already gone somewhere else.
      onSuccess: ({ rule_set_id: rules }) =>
        draft
          ? navigate("/games/new", { replace: true, state: { draft: { ...draft, rules } } })
          : navigate("/rules"),
    });
  }

  const title = editing ? "Change a rule set" : "New rule set";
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
        <Field
          label="Marks to win"
          name="marks_to_win"
          type="number"
          min={1}
          max={choices.most_marks_to_win}
          defaultValue={rules.marks_to_win}
        />
        <fieldset className={styles.contracts}>
          <legend>Special bids</legend>
          {choices.contracts
            .filter((contract) => !contract.required)
            .map((contract) => (
              <Contract key={contract.name} contract={contract} rules={rules} />
            ))}
        </fieldset>
        <Choice
          label="Doubles"
          name="doubles"
          options={DOUBLES}
          value={rules.doubles_are_own_suit ? "own" : "high"}
        />
        <Choice
          label="Leading"
          name="lead"
          options={DECLARED_LEADS}
          value={rules.allow_declared_lead}
        />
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

function Contract({ contract, rules }: { contract: ContractChoice; rules: HouseRules }) {
  const { name, options } = contract;
  const help = useId();
  const [on, setOn] = useState(rules.enabled_contracts.includes(name));
  return (
    <div className={styles.contract}>
      <label>
        <input
          type="checkbox"
          name={name}
          checked={on}
          aria-describedby={help}
          onChange={(event) => setOn(event.target.checked)}
        />
        {contractTitle(name)}
      </label>
      <p id={help}>{CONTRACT_HELP[name]}</p>
      {/* Kept while the contract is off, in case it is turned on again, but not sent. */}
      <fieldset disabled={!on} hidden={!on} aria-label={contractTitle(name)}>
        {Object.entries(options).map(([key, limits]) => (
          <Field
            key={key}
            label={optionLabel(key)}
            name={optionField(name, key)}
            type="number"
            min={limits.minimum}
            max={limits.maximum}
            defaultValue={rules.contract_options[name]?.[key] ?? limits.default}
          />
        ))}
      </fieldset>
    </div>
  );
}

function Choice(props: {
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
