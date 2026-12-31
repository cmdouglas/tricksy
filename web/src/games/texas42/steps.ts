/** What happened between two views of a game of 42. See `game/steps.ts`. */

import { cutShort, stepsBetween as stepsOf } from "../../game/steps";
import type { Bid, Trick, View } from "./types";

/** A hand: bids, then trump, then plays. */
interface Hand {
  dealer: number | null;
  bids: Bid[];
  declarer: number | null;
  contract: string | null;
  points_needed: View["points_needed"];
  trump: number | null;
  /** Whether the contract and trump have both been chosen, so that play can start. */
  named: boolean;
  tricks: Trick[];
  /** Whoever is to act now, if the hand is still going. */
  to_act: number | null;
}

export const stepsBetween = (before: View, after: View): View[] =>
  stepsOf(before, after, { current: handIn, last: lastIn, events: eventsIn, viewAt, dealt });

function handIn(view: View): Hand | null {
  if (!view.hand) return null;
  const { current_trick: current, completed_tricks: completed } = view;
  return {
    ...view,
    named: view.phase === "PLAYING",
    tricks: current?.plays.length ? [...completed, current] : completed,
  };
}

const lastIn = ({ last_hand: last }: View): Hand | null =>
  last && { ...last, tricks: last.completed_tricks, to_act: null, named: true };

const playsOf = (hand: Hand) => hand.tricks.flatMap((trick) => trick.plays);

const eventsIn = (hand: Hand) => [
  hand.dealer,
  ...hand.bids,
  ...(hand.named ? ["named"] : []),
  ...playsOf(hand),
];

/** `view` before anything was played in its hand, with the tiles the player has played put back. */
function dealt(view: View, hand: Hand): View {
  const mine = playsOf(hand).filter((play) => play.seat === view.seat);
  return {
    ...view,
    declined_bids: [],
    hand: [...(view.hand ?? []), ...mine.map((play) => play.domino)],
  };
}

/** `hand` when `count` things had happened in it. `base` is any earlier view of the same hand. */
function viewAt(hand: Hand, count: number, base: View): View {
  const bids = hand.bids.slice(0, count);
  const auctionOver = count >= hand.bids.length && hand.declarer !== null;
  const naming = auctionOver && hand.named && count === hand.bids.length;
  const played = auctionOver && !naming ? count - hand.bids.length - 1 : 0;

  const { completed, current } = cutShort(hand.tricks, played);
  const plays = playsOf(hand);
  const gone = new Set(plays.slice(0, played).map((play) => play.domino));
  const next = auctionOver ? plays[played] : hand.bids[count];
  const high = bids.findLast((bid) => bid.points !== null || bid.marks !== null) ?? null;
  // A bid in marks does not say what it is for, unless it had to be agreed. Its bidder names that;
  // otherwise all there is to name is trump, and whoever does that leads.
  const unsaid = naming && high?.points === null && high.contract === null;
  return {
    ...base,
    phase: naming ? "DECLARING" : auctionOver ? "PLAYING" : "BIDDING",
    dealer: hand.dealer,
    to_act: unsaid ? hand.declarer : (next?.seat ?? hand.to_act),
    bids,
    // Every bid beats the one before it.
    high_bid: high,
    pending_bid: null,
    declarer: auctionOver ? hand.declarer : null,
    contract: auctionOver && !unsaid ? hand.contract : null,
    points_needed: auctionOver && !unsaid ? hand.points_needed : null,
    trump: naming || !auctionOver ? null : hand.trump,
    hand: base.hand?.filter((domino) => !gone.has(domino)) ?? null,
    current_trick: (current && { ...current, points: null }) ?? {
      plays: [],
      declared_suit: null,
      winner: null,
      points: null,
    },
    completed_tricks: completed,
    legal_moves: [],
  };
}
