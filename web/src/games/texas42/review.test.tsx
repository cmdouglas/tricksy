import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ALICE, type Answer, NO_GAMES, open, serve } from "../../test-app";
import recorded from "./recorded-review.json";
import { GAME } from "./test-table";
import type { ReviewedHand } from "./types";

const HANDS = recorded as ReviewedHand[];
const [FIRST, SECOND] = HANDS as [ReviewedHand, ReviewedHand];

const REVIEW: Answer = [200, { ...GAME, hands: HANDS }];
/** The same, with nobody in it whom alice is. */
const THEIRS: Answer = [
  200,
  { ...GAME, hands: HANDS, seats: GAME.seats.map((s) => ({ ...s, player_id: `x${s.seat}` })) },
];
const NOT_OVER: Answer = [409, { error: { code: "GAME_NOT_OVER", message: "x" } }];

function review(query = "", answer = REVIEW, page = "/review") {
  serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "GET /api/games/7F3AKM": [403, { error: { code: "NOT_A_PLAYER", message: "x" } }],
    "GET /api/games/7F3AKM/review": answer,
  });
  return open(`/games/7F3AKM${page}${query}`);
}

const tilesOf = (name: string) =>
  within(screen.getByRole("list", { name: `${name}'s tiles` }))
    .getAllByRole("listitem")
    .map((tile) => tile.textContent);

const step = () => screen.getByRole("status").textContent;

test("a game is gone through a trick at a time, from one hand into the next", async () => {
  const user = review();
  await screen.findByText("Bidding");
  expect(tilesOf("alice")).toEqual(FIRST.hands[1]);

  const next = screen.getByRole("button", { name: "Next trick" });
  await user.click(next);
  expect(step()).toBe(`Trick 1 of ${FIRST.completed_tricks.length}`);
  for (const { seat, domino } of FIRST.completed_tricks[0]?.plays ?? []) {
    const name = GAME.seats[seat]?.username ?? "";
    expect(
      screen.getByRole("img", { name: new RegExp(`^${name} played ${domino}$`) }),
    ).toBeTruthy();
  }
  const played = FIRST.completed_tricks[0]?.plays.find((play) => play.seat === 1)?.domino;
  expect(tilesOf("alice")).toContain(`${played}, played`);

  await user.click(next);
  expect(tilesOf("alice")).toHaveLength(6);
  for (let i = 2; i < FIRST.completed_tricks.length; i += 1) await user.keyboard("{ArrowRight}");
  expect(
    screen.getByText(/bob bid 33 .* and went set\. alice & bot-two take 1 mark\./),
  ).toBeTruthy();

  await user.keyboard("{ArrowRight}");
  expect(step()).toBe("Bidding");
  expect(tilesOf("alice")).toEqual(SECOND.hands[1]);
  await user.click(screen.getByRole("button", { name: "Previous trick" }));
  expect(step()).toBe(`Trick ${FIRST.completed_tricks.length} of ${FIRST.completed_tricks.length}`);
});

test("it can be seen from any seat, with the other hands shown or not", async () => {
  const user = review("?hand=2");
  await screen.findByText("Bidding");
  expect(screen.queryByRole("list", { name: "bob's tiles" })).toBeNull();
  expect(screen.getByRole("img", { name: "bob's tiles, face down" })).toBeTruthy();

  await user.selectOptions(screen.getByLabelText("Seen by"), "bob");
  expect(tilesOf("bob")).toEqual(SECOND.hands[0]);
  expect(screen.queryByRole("list", { name: "alice's tiles" })).toBeNull();

  await user.click(screen.getByRole("switch", { name: "Show all hands" }));
  const names = GAME.seats.map((seat) => seat.username);
  expect(names.map(tilesOf)).toEqual(SECOND.hands);
});

test("an address that asks for too much shows the nearest there is", async () => {
  review("?hand=99&trick=99&seat=9");
  const last = SECOND.completed_tricks.length;
  expect(await screen.findByText(`Trick ${last} of ${last}`)).toBeTruthy();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Next trick" }).disabled).toBe(true);
});

test("a game still being played has nothing to review", async () => {
  review("", NOT_OVER);
  expect(await screen.findByRole("heading", { name: "Nothing to review" })).toBeTruthy();
});

test("somebody who did not play can review it, and its code takes them there", async () => {
  review("", THEIRS, "");
  await screen.findByText("Bidding");
  expect(tilesOf("bob")).toEqual(FIRST.hands[0]);
  expect(screen.queryByRole("link", { name: "Back to the game" })).toBeNull();
  expect(screen.queryByRole("option", { name: /\(you\)/ })).toBeNull();
});

test("somebody else's game is still not theirs to see while it is being played", async () => {
  review("", NOT_OVER, "");
  expect(await screen.findByRole("heading", { name: "Not your table" })).toBeTruthy();
});

test("somebody who did not play is told that a private game is private", async () => {
  review("", [403, { error: { code: "REVIEW_PRIVATE", message: "x" } }]);
  expect(await screen.findByText(/^This game is private/)).toBeTruthy();
});
