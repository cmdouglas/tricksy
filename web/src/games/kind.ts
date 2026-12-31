import type { ReactNode } from "react";
import type { Game, GameReview, View } from "../api";
import type { News } from "../game/news";

/**
 * What the site needs of any game. Each game's `index.ts` is one of these, with its own types for
 * what is only `View` or `unknown` here: it is never given anything but its own.
 *
 * These are methods rather than properties because only then may a game ask for its own types.
 */
export interface Kind {
  name: string;
  /** For somebody choosing what to play. */
  about: string;
  /** A game in play, or just over. */
  Table(props: { game: Game; view: View }): ReactNode;
  /** A finished game, to look back through. */
  Review(props: { game: GameReview; playerId: string | undefined }): ReactNode;
  RulesSummary(props: { rules: unknown }): ReactNode;
  /** The fields of a form for writing house rules, starting from `rules`. */
  RulesFields(props: { rules: unknown; choices: unknown }): ReactNode;
  /** The house rules that those fields say. */
  readRules(form: FormData, choices: unknown): unknown;
  /** The views to show after `before`, in turn, ending with `after`: one for each move between. */
  stepsBetween(before: View, after: View, game: Pick<Game, "house_rules">): View[];
  /** What is worth announcing as one of those steps becomes the next. */
  newsBetween(before: View, after: View, game: Pick<Game, "seats">): News | null;
  /** A side's score with its unit: "3 marks". */
  scoreName(score: number): string;
}
