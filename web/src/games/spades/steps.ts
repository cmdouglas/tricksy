/** What happened between two views of a game of spades. See `game/steps.ts`. */

import { cutShort, stepsBetween as stepsOf } from "../../game/steps";
import { inOrder, isBroken } from "./cards";
import type { Bid, Deck, Game, Trick, View } from "./types";

/** A hand as what happened in it: bids, then plays. */
interface Hand {
  dealer: number | null;
  bids: Bid[];
  tricks: Trick[];
  /** Whoever is to act now, if the hand is still going. */
  to_act: number | null;
}

export function stepsBetween(before: View, after: View, game: Pick<Game, "house_rules">): View[] {
  const { deck } = game.house_rules;
  // They have just looked, or have moved somewhere else: there is nothing to wait for.
  if (before.hand_is_hidden && !after.hand_is_hidden) return [after];
  return stepsOf(before, after, {
    current: handIn,
    last: lastIn,
    events: (hand) => [hand.dealer, ...hand.bids, ...playsOf(hand)],
    viewAt: (hand, count, base) => viewAt(hand, count, base, deck),
    dealt: (view, hand) => dealt(view, hand, deck),
  });
}

function handIn(view: View): Hand | null {
  if (!view.hand && !view.hand_is_hidden) return null;
  const { current_trick: current, completed_tricks: completed } = view;
  return { ...view, tricks: current?.plays.length ? [...completed, current] : completed };
}

const lastIn = ({ last_hand: last }: View): Hand | null =>
  last && { ...last, tricks: last.completed_tricks, to_act: null };

const playsOf = (hand: Hand) => hand.tricks.flatMap((trick) => trick.plays);

function dealt(view: View, hand: Hand, deck: Deck): View {
  const mine = playsOf(hand).filter((play) => play.seat === view.seat);
  return {
    ...view,
    hand: view.hand && inOrder([...view.hand, ...mine.map((p) => p.card)], deck),
  };
}

function viewAt(hand: Hand, count: number, base: View, deck: Deck): View {
  const bids = hand.bids.slice(0, count);
  const plays = playsOf(hand);
  const played = Math.max(0, count - hand.bids.length);
  const { completed, current } = cutShort(hand.tricks, played);
  const gone = new Set(plays.slice(0, played).map((play) => play.card));
  const isBidding = bids.length < 4;
  const next = isBidding ? hand.bids[count] : plays[played];
  return {
    ...base,
    phase: isBidding ? "BIDDING" : "PLAYING",
    dealer: hand.dealer,
    to_act: next?.seat ?? hand.to_act,
    bids,
    spades_broken: isBroken([...completed, current], deck),
    hand: base.hand?.filter((card) => !gone.has(card)) ?? null,
    current_trick: current ?? { plays: [], winner: null },
    completed_tricks: completed,
    legal_moves: [],
  };
}
