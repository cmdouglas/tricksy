/** What is worth stopping the game for a moment to say: a contract, how a hand ended, who won. */

import type { Game, View } from "../api";
import {
  atStart,
  bidName,
  contractName,
  marks,
  namer,
  otherSide,
  sideOf,
  trumpName,
} from "./words";

export interface News {
  title: string;
  detail: string;
  /** For the player's own side. */
  tone: "good" | "bad" | "neutral";
  /** The end of the game, which is said larger, and is worth saying even to somebody who was away. */
  isResult: boolean;
  /** In milliseconds. */
  lasts: number;
}

/** What happened as `before` became `after`, one step of the game later. */
export function newsBetween(before: View, after: View, game: Pick<Game, "seats">): News | null {
  if (after.phase === "GAME_OVER") return before.phase === "GAME_OVER" ? null : resultIn(after);
  if (JSON.stringify(before.last_hand) !== JSON.stringify(after.last_hand)) return handIn(after);
  if (after.phase === "PLAYING" && before.phase !== "PLAYING") return contractIn(after, game);
  return null;
}

function resultIn({ marks: total, seat }: View): News {
  const us = sideOf(seat);
  const [ours, theirs] = [total[us], total[otherSide(us)]];
  const won = ours > theirs;
  return {
    title: won ? "You won" : ours === 0 ? "Skunked" : "You lost",
    detail: `${marks(ours)} to ${theirs}`,
    tone: won ? "good" : "bad",
    isResult: true,
    lasts: 4_000,
  };
}

function handIn({ last_hand: hand, seat }: View): News | null {
  if (!hand) return null;
  const us = sideOf(seat);
  const isOurs = sideOf(hand.declarer) === us;
  const weTake = hand.marks_won[us] > 0;
  const isMade = isOurs === weTake;
  const outcome = isMade ? (isOurs ? "Bid made" : "made it") : isOurs ? "Set" : "set";
  return {
    title: isOurs ? outcome : `Opponents ${outcome}`,
    detail: `${marks(hand.marks_won[weTake ? us : otherSide(us)])} for ${weTake ? "us" : "them"}`,
    tone: weTake ? "good" : "bad",
    isResult: false,
    lasts: 2_200,
  };
}

function contractIn(view: View, game: Pick<Game, "seats">): News | null {
  const { contract, trump, high_bid: bid, declarer, seat } = view;
  if (!bid || declarer === null) return null;
  const trumps = trump === null ? "no trump" : `${trumpName(trump)} trump`;
  const isSpecial = contract !== null && contract !== "standard";
  const bidder = `${atStart(namer(game, seat)(declarer))} bid ${bidName(bid)}`;
  return {
    title: isSpecial ? contractName(contract) : trumps,
    detail: isSpecial && trump !== null ? `${bidder}, ${trumps}` : bidder,
    tone: "neutral",
    isResult: false,
    lasts: 1_800,
  };
}
