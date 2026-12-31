/**
 * What happened between two views of a game, one move at a time.
 *
 * Several players can move between two polls. Every move is still in the later view, or in its
 * `last_hand` if the hand has ended since, so the views in between can be put back together. They are
 * for looking at only: none but the last has any legal moves.
 */

import type { View } from "../api";

/** More than this and the player has been away. Show them where the game is now. */
const MOST = 12;

/** How a game's hands are taken apart and put back together. */
interface Hands<Shown extends View, Hand> {
  /** The hand in progress, if there is one. */
  current: (view: Shown) => Hand | null;
  /** The one before it. */
  last: (view: Shown) => Hand | null;
  /** Everything that has happened in it, in order, starting with who dealt. */
  events: (hand: Hand) => unknown[];
  /** `hand` once `count` things had happened after the deal. `base` is an earlier view of it. */
  viewAt: (hand: Hand, count: number, base: Shown) => Shown;
  /** `view` as it was when its hand had just been dealt. */
  dealt: (view: Shown, hand: Hand) => Shown;
}

/** The views to show after `before`, in turn. The last is always `after` itself. */
export function stepsBetween<Shown extends View, Hand>(
  before: Shown,
  after: Shown,
  hands: Hands<Shown, Hand>,
): Shown[] {
  const steps = [...between(before, after, hands), after];
  return steps.length > MOST ? [after] : steps;
}

function between<Shown extends View, Hand>(
  before: Shown,
  after: Shown,
  { current, last, events, viewAt, dealt }: Hands<Shown, Hand>,
): Shown[] {
  const seen = current(before);
  if (!seen) return [];
  const now = current(after);
  const lengthOf = (hand: Hand) => events(hand).length - 1;
  const continues = (hand: Hand) => same(events(seen), events(hand).slice(0, lengthOf(seen) + 1));

  if (same(last(before), last(after))) {
    if (!now || !continues(now)) return [];
    return range(lengthOf(seen) + 1, lengthOf(now)).map((count) => viewAt(now, count, before));
  }

  // The hand has ended, so its last moves come first. If this is not that hand, a whole one has
  // been missed.
  const ended = last(after);
  if (!ended || !continues(ended)) return [];
  return [
    ...range(lengthOf(seen) + 1, lengthOf(ended) + 1).map((count) => viewAt(ended, count, before)),
    ...(now ? range(0, lengthOf(now)).map((count) => viewAt(now, count, dealt(after, now))) : []),
  ];
}

interface AnyTrick {
  plays: unknown[];
  winner: number | null;
}

/** `tricks` when only `count` of their plays had been made. A trick cut short has no winner. */
export function cutShort<Trick extends AnyTrick>(tricks: Trick[], count: number) {
  const completed: Trick[] = [];
  let left = count;
  for (const trick of tricks) {
    const isWhole = trick.winner !== null && left >= trick.plays.length;
    if (!isWhole) {
      const current =
        left > 0 ? { ...trick, plays: trick.plays.slice(0, left), winner: null } : null;
      return { completed, current };
    }
    completed.push(trick);
    left -= trick.plays.length;
  }
  return { completed, current: null };
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

const range = (from: number, to: number) =>
  Array.from({ length: Math.max(0, to - from) }, (_, index) => from + index);
