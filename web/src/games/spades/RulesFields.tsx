import { Field, Select } from "../../components/Field";
import { DECKS, FIRST_LEAD, NIL } from "./rule-words";
import type { HouseRules, RuleChoices } from "./types";

type Numbers =
  "points_to_win" | "blind_nil_behind" | "bags_per_penalty" | "bag_penalty" | "losing_score";

const NUMBERS: Record<Numbers, { label: string; hint?: string }> = {
  points_to_win: { label: "Points to win" },
  blind_nil_behind: {
    label: "Points behind for blind nil",
    hint: "Blind nil is bid without seeing your hand, for 200 points. A side must be this far behind to bid it, usually 100. Leave it empty for no blind nil.",
  },
  bags_per_penalty: {
    label: "Bags that bring a penalty",
    hint: "A bag is a trick more than a side bid.",
  },
  bag_penalty: { label: "Points the penalty costs", hint: "0 for no penalty." },
  losing_score: {
    label: "Losing score",
    hint: "The game also ends when a side falls this low, such as -200. Leave it empty for no limit.",
  },
};

export function RulesFields({ rules, choices }: { rules: HouseRules; choices: RuleChoices }) {
  const number = (name: Numbers) => {
    const limits = choices.numbers[name];
    return (
      <Field
        {...NUMBERS[name]}
        name={name}
        type="number"
        min={limits?.minimum}
        max={limits?.maximum}
        required={limits?.default !== null}
        defaultValue={rules[name] ?? ""}
      />
    );
  };
  return (
    <>
      {number("points_to_win")}
      <Select label="Nil" name="nil" options={NIL} value={rules.nil ? "on" : "off"} />
      {number("blind_nil_behind")}
      {number("bags_per_penalty")}
      {number("bag_penalty")}
      {number("losing_score")}
      <Select
        label="Deck"
        name="deck"
        options={Object.fromEntries(choices.decks.map((deck) => [deck, DECKS[deck]?.name ?? deck]))}
        value={rules.deck}
      />
      <Select
        label="First lead"
        name="lowest_club_leads"
        options={FIRST_LEAD}
        value={rules.lowest_club_leads ? "on" : "off"}
      />
    </>
  );
}

export function readRules(form: FormData): HouseRules {
  const number = (name: Numbers) => Number(form.get(name));
  return {
    points_to_win: number("points_to_win"),
    nil: form.get("nil") === "on",
    blind_nil_behind: form.get("blind_nil_behind") ? number("blind_nil_behind") : null,
    bags_per_penalty: number("bags_per_penalty"),
    bag_penalty: number("bag_penalty"),
    losing_score: form.get("losing_score") ? number("losing_score") : null,
    deck: form.get("deck") as HouseRules["deck"],
    lowest_club_leads: form.get("lowest_club_leads") === "on",
  };
}
