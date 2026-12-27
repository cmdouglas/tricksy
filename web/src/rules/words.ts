/** What the house rules are called. The API says which there are, and one not listed here still works. */

import { capital } from "../errors";
import { contractName, marks } from "../game/words";

export const contractTitle = (contract: string) => capital(contractName(contract));

export const CONTRACT_HELP: Record<string, string> = {
  nello: "Lose every trick, while your partner sits out. Doubles are a suit of their own.",
  nello_low: "Nello, but a double is the lowest tile of its suit.",
  sevens:
    "Take every trick. Everybody must play their closest tile to seven pips, and the closest wins.",
  plunge: "For a hand full of doubles. If your partner agrees, they name trumps and lead.",
  splash: "A smaller plunge, which your partner does not have to agree to.",
};

const OPTIONS: Record<string, { label: string; says: (value: number) => string }> = {
  minimum_marks: { label: "Fewest marks to bid", says: (n) => `at least ${marks(n)}` },
  minimum_doubles: {
    label: "Fewest doubles to hold",
    says: (n) => `at least ${n === 1 ? "1 double" : `${n} doubles`}`,
  },
};

const plain = (option: string) => option.replaceAll("_", " ");

export const optionLabel = (option: string) => OPTIONS[option]?.label ?? capital(plain(option));

export const optionSays = (option: string, value: number) =>
  OPTIONS[option]?.says(value) ?? `${plain(option)} ${value}`;

export const DOUBLES = {
  high: "A double is the highest tile of its suit",
  own: "Doubles are a suit of their own",
};

export const DECLARED_LEADS = {
  never: "A tile is always led as its higher end",
  first_trick: "Whoever leads the first trick may choose which end leads",
  always: "Whoever leads may choose which end leads",
};
