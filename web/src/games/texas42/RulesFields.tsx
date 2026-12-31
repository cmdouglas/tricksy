import { useId, useState } from "react";
import { Field, Select } from "../../components/Field";
import styles from "./RulesFields.module.css";
import { CONTRACT_HELP, contractTitle, DECLARED_LEADS, DOUBLES, optionLabel } from "./rule-words";
import type { ContractChoice, HouseRules, RuleChoices } from "./types";

/** An option's field. No contract's name has a dot in it. */
const optionField = (contract: string, option: string) => `${contract}.${option}`;

export function readRules(form: FormData, { contracts }: RuleChoices): HouseRules {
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

export function RulesFields({ rules, choices }: { rules: HouseRules; choices: RuleChoices }) {
  return (
    <>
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
      <Select
        label="Doubles"
        name="doubles"
        options={DOUBLES}
        value={rules.doubles_are_own_suit ? "own" : "high"}
      />
      <Select
        label="Leading"
        name="lead"
        options={DECLARED_LEADS}
        value={rules.allow_declared_lead}
      />
    </>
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
