/** What the house rules of spades are called. */

/** Named short enough for a menu on a phone, and then in full. */
export const DECKS: Record<string, { name: string; says: string }> = {
  standard: { name: "Standard", says: "Standard deck" },
  jokers: {
    name: "Jokers, 2♠ high",
    says: "Two jokers and the 2♠ rank above the ace. The 2♣ and 2♥ are left out",
  },
  jokers_and_deuces: {
    name: "Jokers, 2♦ and 2♠ high",
    says: "Two jokers, the 2♦ and the 2♠ rank above the ace, all as spades. The 2♣ and 2♥ are left out",
  },
};

export const NIL = {
  on: "Nil may be bid, for 100 points",
  off: "Everybody must bid at least 1",
};

/** Who may bid blind nil. */
export const blindNil = (behind: number) =>
  behind > 0
    ? `A side at least ${behind} points behind may bid blind nil, for 200 points`
    : "A side that is not ahead may bid blind nil, for 200 points";

export const FIRST_LEAD = {
  off: "The player to the dealer's left",
  on: "The lowest club, whoever has it",
};
