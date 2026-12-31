/** What is worth stopping the game for a moment to say. Each game decides what that is. */
export interface News {
  title: string;
  detail: string;
  /** For the player's own side. */
  tone: "good" | "bad" | "neutral";
  /** The end of the game, which is said larger, and is worth saying even to somebody who was away. */
  isResult: boolean;
  /** In milliseconds. */
  lasts: number;
}
