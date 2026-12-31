import styles from "../../rules/RulesSummary.module.css";
import { contractTitle, DECLARED_LEADS, DOUBLES, optionSays } from "./rule-words";
import type { HouseRules } from "./types";
import { contractName, marks } from "./words";

export function RulesSummary({ rules }: { rules: HouseRules }) {
  const special = rules.enabled_contracts.filter((name) => name !== "standard");
  return (
    <ul className={styles.rules}>
      <li>First to {marks(rules.marks_to_win)}</li>
      <li>Special bids: {special.map(contractName).join(", ") || "none"}</li>
      {Object.entries(rules.contract_options).map(([contract, options]) => (
        <li key={contract}>
          {contractTitle(contract)}:{" "}
          {Object.entries(options)
            .map(([option, value]) => optionSays(option, value))
            .join(", ")}
        </li>
      ))}
      <li>{rules.doubles_are_own_suit ? DOUBLES.own : DOUBLES.high}</li>
      <li>{DECLARED_LEADS[rules.allow_declared_lead]}</li>
    </ul>
  );
}
