/** How spades puts things. */

import type { BySide } from "../../api";
import { sideOf } from "../../game/words";
import type { Bid, FinishedHand, Trick } from "./types";

export { points as scoreName } from "../../game/words";

export const bidName = ({ tricks, blind }: Pick<Bid, "tricks" | "blind">) =>
  tricks > 0 ? String(tricks) : blind ? "blind nil" : "nil";

export const signed = (count: number) => (count > 0 ? `+${count}` : String(count));

export const takenBy = (tricks: Trick[], seat: number) =>
  tricks.filter((trick) => trick.winner === seat).length;

export const takenBySide = (tricks: Trick[], side: keyof BySide) =>
  tricks.filter(({ winner }) => winner !== null && sideOf(winner) === side).length;

/** "7", or "4 + nil": a nil is won or lost by itself, and adds nothing to what the side needs. */
export function sideBid(bids: Bid[], side: keyof BySide): string {
  const its = bids.filter((bid) => sideOf(bid.seat) === side);
  const needed = its.reduce((sum, bid) => sum + bid.tricks, 0);
  const nils = its.filter((bid) => bid.tricks === 0).map(bidName);
  return [...(needed > 0 ? [String(needed)] : []), ...nils].join(" + ");
}

/** "Your side bid 7 and took 8: +71", for one side of a finished hand. */
export function resultOf(hand: FinishedHand, side: keyof BySide, who: string): string {
  const { points, penalty } = hand.results[side];
  const took = takenBySide(hand.completed_tricks, side);
  const bags = penalty < 0 ? `, with ${penalty} for bags` : "";
  return `${who} bid ${sideBid(hand.bids, side)} and took ${took}: ${signed(points)}${bags}.`;
}
