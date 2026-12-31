import { expect, test } from "vitest";
import recorded from "./recorded-games.json";
import { stepsBetween } from "./steps";
import type { View } from "./types";

// Written by tests/web/recorded_games.py: every view one player had of some whole games.
const GAMES = Object.entries(recorded as unknown as Record<string, View[]>);

/**
 * What the steps leave out: a partner being asked about a plunge, which cannot be told afterwards, and
 * the moment before the question that is being asked now.
 */
const isLeftOut = (view: View, after: View) =>
  view !== after &&
  (view.pending_bid !== null ||
    (after.pending_bid !== null &&
      same(view.bids, after.bids) &&
      same(view.last_hand, after.last_hand)));

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

test.each(GAMES)("%s: missed moves come back one at a time, as they were", (_, views) => {
  for (const [from, before] of views.entries()) {
    for (let to = from + 1; to < Math.min(views.length, from + 9); to += 1) {
      const after = views[to] as View;
      const steps = stepsBetween(before, after);
      expect(steps.at(-1)).toBe(after);

      const real = views.slice(from + 1, to + 1).filter((view) => !isLeftOut(view, after));
      // The server deals as it ends a hand. Here the last trick is seen first.
      const shown = steps.filter((view) => !isEndOfHand(view));
      expect(shown.map(summary), `from ${from} to ${to}`).toEqual(real.map(summary));
      expect(steps.length - shown.length).toBe(
        real.filter((view, i) => handsBefore(view) !== handsBefore(real[i - 1] ?? before)).length,
      );
    }
  }

  function handsBefore(view: View) {
    return JSON.stringify(view.last_hand);
  }
});

test("only the present has moves to make", () => {
  const [, views] = GAMES[0] as [string, View[]];
  const steps = stepsBetween(views[0] as View, {
    ...(views[6] as View),
    legal_moves: [{ kind: "PASS" }],
  });
  expect(steps.map((view) => view.legal_moves.length)).toEqual([0, 0, 0, 0, 0, 1]);
});

test("after a long absence only the present is shown", () => {
  const [, views] = GAMES[0] as [string, View[]];
  expect(stepsBetween(views[0] as View, views[20] as View)).toEqual([views[20]]);
  expect(stepsBetween(views[0] as View, views.at(-1) as View)).toEqual([views.at(-1)]);
});

const isEndOfHand = (view: View) => view.phase === "PLAYING" && view.to_act === null;

function summary(view: View) {
  const { declined_bids: _, pending_bid: __, last_hand: ___, marks: ____, ...rest } = view;
  return { ...rest, hand: view.hand && [...view.hand].sort() };
}
