/**
 * Which cards are spades and how high they stand, for showing a hand in order and nothing else. What
 * can be played, and who takes a trick, is for the server to say.
 */

import type { Deck, Trick } from "./types";

export type Suit = "S" | "H" | "C" | "D";

const RANKS = "23456789TJQKA";

/** The spades above the ace, lowest first. */
const ABOVE_THE_ACE: Record<Deck, string[]> = {
  standard: [],
  jokers: ["2S", "LJ", "BJ"],
  jokers_and_deuces: ["2S", "2D", "LJ", "BJ"],
};

export const isSpade = (card: string, deck: Deck) =>
  card.endsWith("S") || ABOVE_THE_ACE[deck].includes(card);

/** Whether a spade has been played on another suit, which leading one does not do. */
export const isBroken = (tricks: (Trick | null)[], deck: Deck) =>
  tricks.some((trick) => {
    const [lead, ...others] = trick?.plays ?? [];
    return lead && !isSpade(lead.card, deck) && others.some((play) => isSpade(play.card, deck));
  });

/** Black and red by turns, so that two suits side by side are easy to tell apart. */
const SUITS: readonly Suit[] = ["S", "H", "C", "D"];

function placeOf(card: string, deck: Deck): number {
  const above = ABOVE_THE_ACE[deck].indexOf(card);
  const suit = isSpade(card, deck) ? 0 : SUITS.indexOf(card.charAt(1) as Suit);
  const rank = above >= 0 ? RANKS.length + above : RANKS.indexOf(card.charAt(0));
  return suit * 100 - rank;
}

/** By suit, with spades first, and the highest first in each. */
export const inOrder = (cards: readonly string[], deck: Deck) =>
  [...cards].sort((a, b) => placeOf(a, deck) - placeOf(b, deck));

const SUIT_NAMES: Record<Suit, string> = {
  S: "spades",
  H: "hearts",
  C: "clubs",
  D: "diamonds",
};
const RANK_NAMES: Record<string, string> = {
  T: "10",
  J: "jack",
  Q: "queen",
  K: "king",
  A: "ace",
};

/** "queen of spades", "10 of hearts" or "big joker". */
export function cardName(card: string): string {
  if (card === "BJ") return "big joker";
  if (card === "LJ") return "little joker";
  const [rank, suit] = [card.charAt(0), card.charAt(1) as Suit];
  return `${RANK_NAMES[rank] ?? rank} of ${SUIT_NAMES[suit]}`;
}
