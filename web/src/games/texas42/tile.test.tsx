import { cleanup, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { isCount, isTrump } from "./Tile";
import { show, VIEW } from "./test-table";

const ALL = [0, 1, 2, 3, 4, 5, 6].flatMap((high) =>
  Array.from({ length: high + 1 }, (_, low) => `${high}-${low}`),
);
const trumps = (trump: number | null, doubles_are_own_suit = false) =>
  ALL.filter((tile) => isTrump(tile, trump, { doubles_are_own_suit }));

test("the count is five tiles, whichever way round they are", () => {
  expect(ALL.filter(isCount)).toEqual(["3-2", "4-1", "5-0", "5-5", "6-4"]);
  expect(isCount("4-6")).toBe(true);
});

test("the trumps are a suit, with its double unless doubles are a suit of their own", () => {
  expect(trumps(5)).toEqual(["5-0", "5-1", "5-2", "5-3", "5-4", "5-5", "6-5"]);
  expect(trumps(5, true)).toEqual(["5-0", "5-1", "5-2", "5-3", "5-4", "6-5"]);
  expect(trumps(7, true)).toEqual(["0-0", "1-1", "2-2", "3-3", "4-4", "5-5", "6-6"]);
  expect(trumps(null)).toEqual([]);
  expect(trumps(null, true)).toEqual([]);
});

/** How a tile in the hand is highlighted. */
const look = (name: string) => {
  const { count, trump } = screen.getByRole("button", { name }).querySelector("svg")?.dataset ?? {};
  return [count && "count", trump && "trump"].filter(Boolean).join(" and ");
};
const looks = () => ["6-4", "5-5", "5-1", "3-1"].map(look);
const hand = ["6-4", "5-5", "5-1", "3-1"];

test("both are highlighted until switched off, each by itself, and that is remembered", async () => {
  const { user } = show({ hand });
  await screen.findByRole("button", { name: "6-4" });
  expect(looks()).toEqual(["count", "count and trump", "trump", ""]);

  await user.click(screen.getByRole("switch", { name: "Count" }));
  expect(looks()).toEqual(["", "trump", "trump", ""]);
  await user.click(screen.getByRole("switch", { name: "Trumps" }));
  expect(looks()).toEqual(["", "", "", ""]);
  await user.click(screen.getByRole("switch", { name: "Count" }));
  expect(looks()).toEqual(["count", "count", "", ""]);

  cleanup();
  show({ hand });
  await screen.findByRole("button", { name: "6-4" });
  expect(looks()).toEqual(["count", "count", "", ""]);
  expect(screen.getByRole("switch", { name: "Trumps" }).ariaChecked).toBe("false");
});

test("the last hand's tricks keep the trumps they were played with", async () => {
  show({
    phase: "BIDDING",
    trump: null,
    hand,
    last_hand: {
      dealer: 0,
      bids: [],
      high_bid: { seat: 1, contract: null, points: 32, marks: null },
      declarer: 1,
      contract: "standard",
      points_needed: VIEW.points_needed,
      trump: 3,
      completed_tricks: [
        {
          plays: [
            { seat: 1, domino: "3-2" },
            { seat: 2, domino: "5-1" },
          ],
          declared_suit: null,
          winner: 1,
          points: 6,
        },
      ],
      marks_won: { north_south: 0, east_west: 1 },
    },
  });
  await screen.findByRole("button", { name: "6-4" });
  expect(looks()).toEqual(["count", "count", "", ""]);
  const played = (label: string) =>
    document.querySelector(`[role="img"][aria-label="${label}"] svg`) as SVGElement;
  expect({ ...played("you 3-2").dataset }).toEqual({ count: "true", trump: "true" });
  expect({ ...played("bot-one 5-1").dataset }).toEqual({});
});
