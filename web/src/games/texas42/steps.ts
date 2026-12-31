/**
 * What happened between two views of a game, one move at a time.
 *
 * Several players can move between two polls. Every move is still in the later view, or in its
 * `last_hand` if the hand has ended since, so the views in between can be put back together. They are
 * for looking at only: none but the last has any legal moves.
 */

import type { Bid, Trick, View } from "./types";

/** More than this and the player has been away. Show them where the game is now. */
const MOST = 12;

/** A hand as a list of things that happened, in order: bids, then trump, then plays. */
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

/** The views to show after `before`, in turn. The last is always `after` itself. */
export function stepsBetween(before: View, after: View): View[] {
  const steps = [...between(before, after), after];
  return steps.length > MOST ? [after] : steps;
}

function between(before: View, after: View): View[] {
  const seen = handIn(before);
  if (!seen) return [];
  const now = handIn(after);

  if (same(before.last_hand, after.last_hand)) {
    if (!now || !continues(seen, now)) return [];
    return range(lengthOf(seen) + 1, lengthOf(now)).map((count) => viewAt(now, count, before));
  }

  // The hand has ended, so its last moves come first. If this is not that hand, a whole one has
  // been missed.
  const last = after.last_hand && {
    ...after.last_hand,
    tricks: after.last_hand.completed_tricks,
    to_act: null,
    named: true,
  };
  if (!last || !continues(seen, last)) return [];
  return [
    ...range(lengthOf(seen) + 1, lengthOf(last) + 1).map((count) => viewAt(last, count, before)),
    ...(now ? range(0, lengthOf(now)).map((count) => viewAt(now, count, dealt(after, now))) : []),
  ];
}

function handIn(view: View): Hand | null {
  if (!view.hand) return null;
  const { current_trick: current, completed_tricks: completed } = view;
  return {
    ...view,
    named: view.phase === "PLAYING",
    tricks: current?.plays.length ? [...completed, current] : completed,
  };
}

const playsOf = (hand: Hand) => hand.tricks.flatMap((trick) => trick.plays);

const lengthOf = (hand: Hand) => hand.bids.length + (hand.named ? 1 : 0) + playsOf(hand).length;

function continues(earlier: Hand, later: Hand): boolean {
  const plays = playsOf(earlier);
  return (
    earlier.dealer === later.dealer &&
    same(earlier.bids, later.bids.slice(0, earlier.bids.length)) &&
    same(plays, playsOf(later).slice(0, plays.length))
  );
}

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

  const tricks: Trick[] = [];
  let left = played;
  for (const trick of hand.tricks) {
    if (left <= 0) break;
    const whole = trick.winner !== null && left >= trick.plays.length;
    tricks.push(
      whole ? trick : { ...trick, plays: trick.plays.slice(0, left), winner: null, points: null },
    );
    left -= trick.plays.length;
  }
  const current = tricks.at(-1)?.winner === null ? tricks.pop() : undefined;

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
    current_trick: current ?? { plays: [], declared_suit: null, winner: null, points: null },
    completed_tricks: tricks,
    legal_moves: [],
  };
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

const range = (from: number, to: number) =>
  Array.from({ length: Math.max(0, to - from) }, (_, index) => from + index);
