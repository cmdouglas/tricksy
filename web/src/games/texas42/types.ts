/** What the API says of a game of 42. */

import type * as Shared from "../../api";
import type { BySide } from "../../api";

export type Game = Shared.Game<View, HouseRules>;

export type GameReview = Shared.GameReview<ReviewedHand, HouseRules>;

export interface HouseRules {
  enabled_contracts: string[];
  /** Only the options that differ from the contract's own. */
  contract_options: Record<string, Record<string, number>>;
  doubles_are_own_suit: boolean;
  allow_declared_lead: "never" | "first_trick" | "always";
  marks_to_win: number;
}

/** What a set of house rules may say. */
export interface RuleChoices {
  contracts: ContractChoice[];
  most_marks_to_win: number;
}

export interface ContractChoice {
  name: string;
  /** Played at every table. */
  required: boolean;
  options: Record<string, { default: number; minimum: number; maximum: number }>;
}

/** A pass has neither `points` nor `marks`. */
export interface Bid {
  seat: number;
  contract: string | null;
  points: number | null;
  marks: number | null;
}

export interface Trick {
  plays: { seat: number; domino: string }[];
  declared_suit: number | null;
  winner: number | null;
  /** What it was worth, once somebody has taken it. */
  points: number | null;
}

/** What one player may see: the output of `project()` in the engine. */
export interface View extends Shared.View {
  phase: "BIDDING" | "DECLARING" | "PLAYING" | "GAME_OVER";
  seat: number;
  dealer: number | null;
  to_act: number | null;
  marks: BySide;
  bids: Bid[];
  high_bid: Bid | null;
  pending_bid: Bid | null;
  declined_bids: Bid[];
  declarer: number | null;
  contract: string | null;
  /** To win the hand. Null until there is a contract, and for one that is not won on points. */
  points_needed: BySide | null;
  trump: number | null;
  hand: string[] | null;
  current_trick: Trick | null;
  completed_tricks: Trick[];
  last_hand: FinishedHand | null;
  legal_moves: Move[];
}

export interface FinishedHand {
  dealer: number;
  bids: Bid[];
  high_bid: Bid;
  declarer: number;
  contract: string;
  points_needed: BySide | null;
  trump: number | null;
  completed_tricks: Trick[];
  marks_won: BySide;
}

/** A hand of a finished game, with what was not public while it was played. */
export interface ReviewedHand extends FinishedHand {
  /** The seven tiles dealt to each seat, in order of seat. */
  hands: string[][];
  /** Each side's, before this hand. */
  marks: BySide;
  declined_bids: Bid[];
}

/** Only ever one the server offered in `legal_moves`, sent back as it came. */
export type Move =
  | { kind: "BID"; contract: string | null; points: number | null; marks: number | null }
  | { kind: "PASS" }
  | { kind: "CONFIRM_BID"; accept: boolean }
  | { kind: "DECLARE_CONTRACT"; contract: string; trump: number | null }
  | { kind: "PLAY_DOMINO"; domino: string; declared_suit: number | null };
