/** What the API says of a game of spades. */

import type * as Shared from "../../api";
import type { BySide } from "../../api";

export type Game = Shared.Game<View, HouseRules>;

export type GameReview = Shared.GameReview<ReviewedHand, HouseRules>;

export type Deck = "standard" | "jokers" | "jokers_and_deuces";

export interface HouseRules {
  points_to_win: number;
  nil: boolean;
  bags_per_penalty: number;
  bag_penalty: number;
  losing_score: number | null;
  deck: Deck;
  /** Whether whoever holds the lowest club leads it to the first trick. */
  lowest_club_leads: boolean;
  /** How far behind a side must be to bid blind nil, or null if nobody may. */
  blind_nil_behind: number | null;
}

/** What a set of house rules may say. */
export interface RuleChoices {
  /** By the name of the rule. One with no default can be left out. */
  numbers: Record<string, { default: number | null; minimum: number; maximum: number }>;
  decks: string[];
}

/** A bid of no tricks is nil. */
export interface Bid {
  seat: number;
  tricks: number;
  /** Made before seeing the hand. Only a nil can be. */
  blind: boolean;
}

export interface Trick {
  /** A card is a rank and a suit, "QS" or "TH", or else "BJ" or "LJ". */
  plays: { seat: number; card: string }[];
  winner: number | null;
}

export interface Score {
  points: number;
  /** Since the last penalty. */
  bags: number;
}

/** What one player may see: the output of `project()` in the engine. */
export interface View extends Shared.View {
  phase: "BIDDING" | "PLAYING" | "GAME_OVER";
  scores: BySide<Score>;
  bids: Bid[];
  hand: string[] | null;
  /** Whether there is a hand that the player may not see yet, as they can still bid blind nil. */
  hand_is_hidden: boolean;
  spades_broken: boolean;
  current_trick: Trick | null;
  completed_tricks: Trick[];
  last_hand: FinishedHand | null;
  legal_moves: Move[];
}

/** What a hand did to one side's score. */
export interface Result {
  bid_points: number;
  nil_points: number;
  bags: number;
  penalty: number;
  /** All of them together. */
  points: number;
}

export interface FinishedHand {
  dealer: number;
  bids: Bid[];
  completed_tricks: Trick[];
  results: BySide<Result>;
}

/** A hand of a finished game, with what was not public while it was played. */
export interface ReviewedHand extends FinishedHand {
  /** The thirteen cards dealt to each seat, in order of seat. */
  hands: string[][];
  /** Each side's, before this hand. */
  scores: BySide<Score>;
}

export type Move =
  | { kind: "BID"; tricks: number; blind: boolean }
  | { kind: "LOOK" }
  | { kind: "PLAY_CARD"; card: string };
