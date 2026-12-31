import { kindNamed } from "../games";

/** A table's or a rule set's house rules, as the game they are for puts them. */
export function RulesSummary({ of: { kind, house_rules } }: { of: Ruled }) {
  const game = kindNamed(kind);
  return game && <game.RulesSummary rules={house_rules} />;
}

interface Ruled {
  kind: string;
  house_rules: unknown;
}
