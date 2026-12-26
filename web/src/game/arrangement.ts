/**
 * How the player has laid out their own hand. It stays in this browser: the server and the other
 * players know nothing of it, and a move always names a tile the server's way round.
 */

import { useState } from "react";

const STORED = "tricksy.hands";
/** Games whose layout is remembered. Older ones are forgotten. */
const MOST = 20;

/** Tiles in the order shown, each written as it stands: "4-6" is the 6-4 turned round. */
type Layout = readonly string[];

export const turned = (tile: string) => tile.split("-").reverse().join("-");

const isSame = (a: string, b: string) => a === b || a === turned(b);

/**
 * `hand` as the player last laid it out. Tiles only ever leave a hand, so one that the layout does not
 * have means a new deal, which starts afresh.
 */
export function arrange(hand: Layout, layout: Layout): Layout {
  const shown = layout.filter((tile) => hand.some((held) => isSame(held, tile)));
  return shown.length === hand.length ? shown : hand;
}

function readAll(): [game: string, layout: Layout][] {
  try {
    return JSON.parse(localStorage.getItem(STORED) ?? "[]");
  } catch {
    return [];
  }
}

export function useArrangement(game: string, hand: Layout) {
  const [layout, setLayout] = useState<Layout>(
    () => readAll().find(([stored]) => stored === game)?.[1] ?? [],
  );
  const save = (next: Layout) => {
    setLayout(next);
    const others = readAll().filter(([stored]) => stored !== game);
    localStorage.setItem(STORED, JSON.stringify([...others, [game, next]].slice(-MOST)));
  };
  return [arrange(hand, layout), save] as const;
}
