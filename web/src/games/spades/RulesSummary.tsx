import styles from "../../rules/RulesSummary.module.css";
import { blindNil, DECKS, NIL } from "./rule-words";
import type { HouseRules } from "./types";
import { scoreName } from "./words";

export function RulesSummary({ rules }: { rules: HouseRules }) {
  return (
    <ul className={styles.rules}>
      <li>First to {scoreName(rules.points_to_win)}</li>
      <li>{rules.nil ? NIL.on : NIL.off}</li>
      {rules.blind_nil_behind !== null && <li>{blindNil(rules.blind_nil_behind)}</li>}
      <li>
        {rules.bag_penalty > 0
          ? `Every ${rules.bags_per_penalty} bags cost ${scoreName(rules.bag_penalty)}`
          : "No penalty for bags"}
      </li>
      {rules.losing_score !== null && (
        <li>The game also ends when a side falls to {rules.losing_score}</li>
      )}
      {rules.lowest_club_leads && (
        <li>
          Whoever holds the {rules.deck === "standard" ? "2♣" : "3♣"} leads it to the first trick
        </li>
      )}
      <li>{DECKS[rules.deck]?.says ?? rules.deck}</li>
    </ul>
  );
}
