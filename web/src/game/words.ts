/** Names for what the API numbers, the same in every game. The CLI has its own copy (DESIGN.md §7). */

import type { BySide, Game } from "../api";
import { capital, explain } from "../errors";

export { capital };

export const SEATS = ["North", "East", "South", "West"] as const;

export const points = (count: number) => `${count} ${count === 1 ? "point" : "points"}`;

/** Partners sit opposite. */
export const sideOf = (seat: number): keyof BySide =>
  seat % 2 === 0 ? "north_south" : "east_west";

export const otherSide = (side: keyof BySide): keyof BySide =>
  side === "north_south" ? "east_west" : "north_south";

/** Names a seat's player as the one reading would: `you` for themselves. */
export function namer(game: Pick<Game, "seats">, mySeat: number) {
  return (seat: number) =>
    seat === mySeat
      ? "you"
      : (game.seats.find((s) => s.seat === seat)?.username ?? SEATS[seat] ?? "somebody");
}

/** For a name that starts a sentence. A username is left as its owner wrote it. */
export const atStart = (name: string) => (name === "you" ? "You" : name);

export const explainRefusal = (error: Error) =>
  explain(error, {
    OUT_OF_TURN: "The game had already moved on. This is how it is now.",
    VERSION_CONFLICT: "The game had already moved on. This is how it is now.",
    SEAT_TAKEN: "Somebody has just taken that seat.",
    NO_BOT_AVAILABLE: "There are no more bots to add.",
    GAME_NOT_JOINABLE: "The game has already started.",
  });
