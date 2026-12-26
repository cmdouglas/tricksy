/** Names for what the API numbers. The CLI keeps its own copy too (DESIGN.md §7). */

import { ApiError, type Bid, type FinishedHand, type Game, type Marks } from "../api";

export const SEATS = ["North", "East", "South", "West"] as const;

const SUITS = ["blanks", "aces", "deuces", "treys", "fours", "fives", "sixes", "doubles"];

export const suitName = (suit: number) => SUITS[suit] ?? String(suit);

export const trumpName = (trump: number | null) => (trump === null ? "no trump" : suitName(trump));

export const contractName = (contract: string) => contract.replaceAll("_", " ");

export const marks = (count: number) => (count === 1 ? "1 mark" : `${count} marks`);

/** "pass", "32", "2 marks", or "plunge, 4 marks", which had to be named to be agreed. */
export function bidName(bid: Omit<Bid, "seat">): string {
  if (bid.marks === null) return bid.points === null ? "pass" : String(bid.points);
  return bid.contract ? `${contractName(bid.contract)}, ${marks(bid.marks)}` : marks(bid.marks);
}

/** Partners sit opposite. */
export const sideOf = (seat: number): keyof Marks => (seat % 2 === 0 ? "north_south" : "east_west");

export const otherSide = (side: keyof Marks): keyof Marks =>
  side === "north_south" ? "east_west" : "north_south";

/** Names a seat's player as the one reading would: `you` for themselves. */
export function namer(game: Game, mySeat: number) {
  return (seat: number) =>
    seat === mySeat
      ? "you"
      : (game.seats.find((s) => s.seat === seat)?.username ?? SEATS[seat] ?? "somebody");
}

/** For a name that starts a sentence. A username is left as its owner wrote it. */
export const atStart = (name: string) => (name === "you" ? "You" : name);

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** The contract being played, if it is a special one that the bid did not name. */
export const unnamedContract = (bid: Bid, contract: string | null) =>
  contract === null || contract === "standard" || bid.contract ? null : contractName(contract);

/** "fives trump", "nello", or "splash, fives trump". */
function playedAs({ high_bid, contract, trump }: FinishedHand): string {
  const parts = [unnamedContract(high_bid, contract), trump !== null && `${suitName(trump)} trump`];
  return parts.filter(Boolean).join(", ") || "no trump";
}

/** "You bid 32 with fives trump and made it. Your side takes 1 mark." */
export function resultOf(hand: FinishedHand, mySeat: number, name: (seat: number) => string) {
  const declaring = sideOf(hand.declarer);
  const winner = hand.marks_won[declaring] > 0 ? declaring : otherSide(declaring);
  const outcome = winner === declaring ? "made it" : "went set";
  const whose = winner === sideOf(mySeat) ? "Your side takes" : "The other side takes";
  return (
    `${atStart(name(hand.declarer))} bid ${bidName(hand.high_bid)} with ${playedAs(hand)} and ${outcome}. ` +
    `${whose} ${marks(hand.marks_won[winner])}.`
  );
}

export function explainRefusal(error: Error): string {
  if (!(error instanceof ApiError) || error.status >= 500)
    return "Cannot reach the server. Try again in a moment.";
  switch (error.code) {
    case "OUT_OF_TURN":
    case "VERSION_CONFLICT":
      return "The game had already moved on. This is how it is now.";
    case "SEAT_TAKEN":
      return "Somebody has just taken that seat.";
    case "NO_BOT_AVAILABLE":
      return "There are no more bots to add.";
    case "GAME_NOT_JOINABLE":
      return "The game has already started.";
    default:
      return `${capital(error.message)}.`;
  }
}
