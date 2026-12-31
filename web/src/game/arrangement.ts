/**
 * How the player has laid out their own hand. It stays in this browser: the server and the other
 * players know nothing of it, and a move always names a tile the server's way round.
 */

import { useState } from "react";

const STORED = "tricksy.hands";
/** Games whose layout is remembered. Older ones are forgotten. */
const MOST = 20;

/** Tiles or cards in the order shown, each as it stands: a domino's "4-6" is the 6-4 turned round. */
type Layout = readonly string[];

/** Names a piece as it is the other way round, in a game where that is another name. */
export type Turned = (piece: string) => string;

/**
 * `hand` as the player last laid it out. Nothing is ever added to a hand, so a piece that the layout does
 * not have means a new deal, which starts afresh.
 */
export function arrange(hand: Layout, layout: Layout, turned: Turned = (piece) => piece): Layout {
  const shown = layout.filter((piece) => hand.includes(piece) || hand.includes(turned(piece)));
  return shown.length === hand.length ? shown : hand;
}

function readAll(): [game: string, layout: Layout][] {
  try {
    return JSON.parse(localStorage.getItem(STORED) ?? "[]");
  } catch {
    return [];
  }
}

export function useArrangement(game: string, hand: Layout, turned: Turned | undefined) {
  const [layout, setLayout] = useState<Layout>(
    () => readAll().find(([stored]) => stored === game)?.[1] ?? [],
  );
  const save = (next: Layout) => {
    setLayout(next);
    const others = readAll().filter(([stored]) => stored !== game);
    localStorage.setItem(STORED, JSON.stringify([...others, [game, next]].slice(-MOST)));
  };
  return [arrange(hand, layout, turned), save] as const;
}
