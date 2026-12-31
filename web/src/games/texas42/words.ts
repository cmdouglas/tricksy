/** Names for what the API numbers in 42. The CLI keeps its own copy too (DESIGN.md §7). */

import type { BySide } from "../../api";
import { atStart, otherSide, sideOf } from "../../game/words";
import type { Bid, FinishedHand } from "./types";

const SUITS = ["blanks", "aces", "deuces", "treys", "fours", "fives", "sixes", "doubles"];

export const suitName = (suit: number) => SUITS[suit] ?? String(suit);

export const trumpName = (trump: number | null) => (trump === null ? "no trump" : suitName(trump));

export const contractName = (contract: string) => contract.replaceAll("_", " ");

export const marks = (count: number) => (count === 1 ? "1 mark" : `${count} marks`);

/** "pass", "32", "2 marks", or "plunge, 4 marks", which had to be named to be agreed. */
export function bidName(bid: Omit<Bid, "seat">): string {
  if (bid.marks === null) return bid.points === null ? "pass" : String(bid.points);
  return bid.contract ? `${contractName(bid.contract)}, ${marks(bid.marks)}` : marks(bid.marks);
}

/** The contract being played, if it is a special one that the bid did not name. */
export const unnamedContract = (bid: Bid, contract: string | null) =>
  contract === null || contract === "standard" || bid.contract ? null : contractName(contract);

/** "fives trump", "nello", or "splash, fives trump". */
function playedAs({ high_bid, contract, trump }: FinishedHand): string {
  const parts = [unnamedContract(high_bid, contract), trump !== null && `${suitName(trump)} trump`];
  return parts.filter(Boolean).join(", ") || "no trump";
}

/** "You bid 32 with fives trump and made it. Your side takes 1 mark." */
export function resultOf(
  hand: FinishedHand,
  name: (seat: number) => string,
  /** The side with its verb: "Your side takes". */
  takes: (side: keyof BySide) => string,
) {
  const declaring = sideOf(hand.declarer);
  const winner = hand.marks_won[declaring] > 0 ? declaring : otherSide(declaring);
  const outcome = winner === declaring ? "made it" : "went set";
  return (
    `${atStart(name(hand.declarer))} bid ${bidName(hand.high_bid)} with ${playedAs(hand)} and ${outcome}. ` +
    `${takes(winner)} ${marks(hand.marks_won[winner])}.`
  );
}
