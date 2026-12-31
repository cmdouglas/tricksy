import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { BySide, GameEntry } from "./api";
import { ALICE, type Answer, NO_GAMES, open, serve } from "./test-app";

const PEOPLE = ["bob", "alice", "carol", "dave"].map((username, seat) => ({
  seat,
  player_id: username,
  username,
  is_bot: false,
}));

/** Alice sits East, with dave. */
const game = (game_id: string, status: GameEntry["status"], more: Partial<GameEntry> = {}) => ({
  game_id,
  kind: "texas42",
  status,
  seat: 1,
  is_my_turn: false,
  version: 3,
  seats: PEOPLE,
  seat_count: 4,
  scores: null,
  ...more,
});

const score = (north_south: number, east_west: number): { scores: BySide } => ({
  scores: { north_south, east_west },
});

const pageOf = (games: GameEntry[], page = 1, pages = 1, total = games.length): Answer => [
  200,
  { games, page, pages, total },
];

const ACTIVE = "GET /api/players/me/games/active?page=1&size=10";
const FINISHED = "GET /api/players/me/games/finished?page=1&size=10";

const visit = (path: string, answers: Record<string, Answer>) => {
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    ...answers,
  });
  return { user: open(path), server };
};

test("each game says who is playing, the score and how it ended", async () => {
  visit("/", {
    [ACTIVE]: pageOf([
      game("DDDDDD", "ACTIVE", { is_my_turn: true, ...score(1, 0) }),
      game("CCCCCC", "ACTIVE", score(2, 5)),
      game("BBBBBB", "WAITING", { seats: PEOPLE.slice(0, 2) }),
    ]),
    [FINISHED]: pageOf([
      game("AAAAAA", "COMPLETE", score(3, 7)),
      game("EEEEEE", "COMPLETE", score(7, 6)),
      game("FFFFFF", "COMPLETE", { kind: "spades", ...score(1, 512) }),
    ]),
  });
  await screen.findByText("DDDDDD");
  const headings = screen.getAllByRole("heading", { level: 2 });
  expect(headings.map((heading) => heading.textContent)).toEqual([
    "Your turn",
    "Waiting for somebody else",
    "Waiting for players",
    "Finished",
  ]);
  expect(screen.getAllByRole("listitem").map((row) => row.textContent)).toEqual([
    "DDDDDDalice & dave0 markscarol & bob1 mark",
    "CCCCCCalice & dave5 markscarol & bob2 marks",
    "BBBBBBalice & open seatopen seat & bob",
    "AAAAAAYou wonalice & dave7 markscarol & bob3 marks",
    "EEEEEEYou lostalice & dave6 markscarol & bob7 marks",
    "FFFFFFSpadesYou wonalice & dave512 pointscarol & bob1 point",
  ]);
  expect(screen.queryByRole("link", { name: /^Show all/ })).toBeNull();
});

test("the rest of the games are a link away, a page at a time", async () => {
  const some = (from: string) => [game(from.repeat(6), "COMPLETE", score(7, 0))];
  const { user } = visit("/", {
    [FINISHED]: pageOf(some("A"), 1, 3, 25),
    "GET /api/players/me/games/finished?page=1&size=20": pageOf(some("B"), 1, 2, 25),
    "GET /api/players/me/games/finished?page=2&size=20": pageOf(some("C"), 2, 2, 25),
  });
  await user.click(await screen.findByRole("link", { name: "Show all 25 finished games" }));
  expect(await screen.findByRole("heading", { name: "Finished games" })).toBeTruthy();
  const pages = await screen.findByRole("navigation", { name: "Pages" });
  expect(pages.textContent).toBe("Page 1 of 2Next");
  await user.click(within(pages).getByRole("link", { name: "Next" }));
  expect(await screen.findByText("CCCCCC")).toBeTruthy();
  expect(pages.textContent).toBe("PreviousPage 2 of 2");
});

test("a page number that is not one shows the first", async () => {
  visit("/my-games/active?page=-3.5", {
    "GET /api/players/me/games/active?page=1&size=20": pageOf([]),
  });
  expect(await screen.findByText("There are none.")).toBeTruthy();
});
