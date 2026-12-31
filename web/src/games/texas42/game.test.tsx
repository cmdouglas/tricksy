import { cleanup, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ALICE, NO_GAMES, open, serve } from "../../test-app";
import { GAME, play, SEATS, show, VIEW } from "./test-table";
import type { Game, Move, View } from "./types";

test("a play is the server's own move, sent back unchanged and only once confirmed", async () => {
  const { user, moves } = show({ legal_moves: [play("6-4"), play("3-1")] });
  const tile = await screen.findByRole("button", { name: "6-4" });
  expect(screen.getByRole("button", { name: "5-5" }).ariaDisabled).toBe("true");
  await user.click(screen.getByRole("button", { name: "5-5" }));
  expect(screen.queryByRole("button", { name: "Play 5-5" })).toBeNull();

  await user.click(screen.getByRole("button", { name: "3-1" }));
  await user.click(tile);
  expect(moves()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Play 6-4" }));

  expect(moves()).toMatchObject([{ body: play("6-4"), key: "web-12" }]);
  expect(await screen.findByText("Waiting for bot-one to lead.")).toBeTruthy();
});

test("a tile that can lead as either end asks which", async () => {
  const { user, moves } = show({ legal_moves: [play("6-4"), play("6-4", 4), play("5-5")] });
  await user.click(await screen.findByRole("button", { name: "6-4" }));
  expect(screen.getByRole("button", { name: "Play 6-4" })).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Play 6-4 as fours" }));
  expect(moves()[0]?.body).toEqual(play("6-4", 4));
});

test("the only tile that can be played is already picked", async () => {
  show({ legal_moves: [play("5-5")] });
  expect(await screen.findByRole("button", { name: "Play 5-5" })).toBeTruthy();
});

const bid = (contract: string | null, points: number | null, marks: number | null): Move => ({
  kind: "BID",
  contract,
  points,
  marks,
});

const AUCTION: Partial<View> = {
  phase: "BIDDING",
  declarer: null,
  contract: null,
  trump: null,
  high_bid: null,
};

test("bidding offers what is legal, special contracts too", async () => {
  const { user, moves } = show({
    ...AUCTION,
    legal_moves: [
      bid(null, 31, null),
      bid(null, null, 2),
      bid("plunge", null, 4),
      { kind: "PASS" },
    ],
  });
  expect(await screen.findByText("Your turn to bid.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "2 marks" })).toBeTruthy();
  const group = screen.getByRole("group", { name: "Plunge, in marks" });
  await user.click(within(group).getByRole("button", { name: "plunge, 4 marks" }));
  await user.click(screen.getByRole("button", { name: "Bid plunge, 4 marks" }));
  expect(moves()[0]?.body).toEqual(bid("plunge", null, 4));
});

test("passing takes one press", async () => {
  const { user, moves } = show({
    ...AUCTION,
    legal_moves: [bid(null, 30, null), { kind: "PASS" }],
  });
  await user.click(await screen.findByRole("button", { name: "Pass" }));
  expect(moves()[0]?.body).toEqual({ kind: "PASS" });
});

test("a dealer who cannot pass is told so", async () => {
  show({ ...AUCTION, legal_moves: [bid(null, 30, null)] });
  expect(await screen.findByText("Your turn to bid, and you cannot pass.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Pass" })).toBeNull();
});

test("a partner's plunge can be refused", async () => {
  const { user, moves } = show({
    ...AUCTION,
    pending_bid: { seat: 3, contract: "plunge", points: null, marks: 4 },
    legal_moves: [
      { kind: "CONFIRM_BID", accept: true },
      { kind: "CONFIRM_BID", accept: false },
    ],
  });
  expect(await screen.findByText("Your turn to answer bot-two.")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Refuse" }));
  expect(moves()[0]?.body).toEqual({ kind: "CONFIRM_BID", accept: false });
});

test("trump is chosen, then confirmed", async () => {
  const { user, moves } = show({
    phase: "DECLARING",
    trump: null,
    legal_moves: [
      { kind: "DECLARE_CONTRACT", contract: "standard", trump: 0 },
      { kind: "DECLARE_CONTRACT", contract: "standard", trump: 5 },
    ],
  });
  await user.click(await screen.findByRole("button", { name: "Fives" }));
  await user.click(screen.getByRole("button", { name: "Play with fives as trump" }));
  expect(moves()[0]?.body).toEqual({ kind: "DECLARE_CONTRACT", contract: "standard", trump: 5 });
});

const MARKS_BID = { seat: 1, contract: null, points: null, marks: 2 };

test("the winner of a bid in marks says what it was for", async () => {
  const nello: Move = { kind: "DECLARE_CONTRACT", contract: "nello", trump: null };
  const { user, moves } = show({
    phase: "DECLARING",
    contract: null,
    trump: null,
    high_bid: MARKS_BID,
    legal_moves: [nello, { kind: "DECLARE_CONTRACT", contract: "standard", trump: 5 }],
  });
  expect(await screen.findByText("Your turn to choose what to play.")).toBeTruthy();
  const others = screen.getByRole("group", { name: "Or play" });
  await user.click(within(others).getByRole("button", { name: "Nello" }));
  await user.click(screen.getByRole("button", { name: "Play nello" }));
  expect(moves()[0]?.body).toEqual(nello);
});

test("once it is chosen, everybody can see what is being played", async () => {
  show({ contract: "nello", trump: null, high_bid: MARKS_BID });
  expect(await screen.findByText("nello")).toBeTruthy();
});

test("a finished trick stays until the next lead, and says who took it", async () => {
  show({
    completed_tricks: [
      {
        plays: [
          { seat: 1, domino: "6-6" },
          { seat: 2, domino: "6-1" },
        ],
        declared_suit: null,
        winner: 1,
        points: 1,
      },
    ],
    legal_moves: [play("6-4")],
  });
  expect(await screen.findByText("You took the trick. Your turn to lead.")).toBeTruthy();
  expect(screen.getByRole("img", { name: "bot-one played 6-1" })).toBeTruthy();
});

const taken = (winner: number, points: number) => ({
  plays: [{ seat: winner, domino: `${points}` }],
  declared_suit: null,
  winner,
  points,
});

test("the score says how many points each side has and needs", async () => {
  show({ completed_tricks: [taken(1, 11), taken(0, 6), taken(3, 1)] });
  const row = (side: string) => screen.getByRole("row", { name: new RegExp(`^${side}`) });
  expect(await screen.findByRole("columnheader", { name: "Points" })).toBeTruthy();
  expect(within(row("Us")).getByText("12").textContent).toBe("12/32");
  expect(within(row("Them")).getByText("6").textContent).toBe("6/11");
});

test("a contract that is not won on points shows none", async () => {
  show({ contract: "nello", trump: null, points_needed: null, completed_tricks: [taken(0, 11)] });
  expect(await screen.findByRole("columnheader", { name: "Tricks" })).toBeTruthy();
  expect(screen.queryByRole("columnheader", { name: "Points" })).toBeNull();
});

const LAST_HAND = {
  dealer: 3,
  bids: [],
  high_bid: { seat: 0, contract: null, points: 30, marks: null },
  declarer: 0,
  contract: "standard",
  points_needed: { north_south: 30, east_west: 13 },
  trump: 2,
  completed_tricks: [],
  marks_won: { north_south: 0, east_west: 1 },
};

test("the hand before is summed up while the next is bid", async () => {
  show({ ...AUCTION, last_hand: LAST_HAND });
  const words = "bob bid 30 with deuces trump and went set. Your side takes 1 mark.";
  expect(await screen.findByText(`Last hand: ${words}`)).toBeTruthy();
});

test("the end says who won, with nothing left to do", async () => {
  show(
    {
      phase: "GAME_OVER",
      to_act: null,
      hand: null,
      current_trick: null,
      dealer: null,
      declarer: null,
      high_bid: null,
      marks: { north_south: 4, east_west: 7 },
      last_hand: LAST_HAND,
    },
    { status: "COMPLETE" },
  );
  expect(await screen.findByRole("heading", { name: "You won" })).toBeTruthy();
  expect(screen.getByText("7 marks to 4.")).toBeTruthy();
  expect(screen.queryByRole("status")).toBeNull();
});

test("a move the game has left behind says so and shows the game as it is", async () => {
  const { user, server } = show({ legal_moves: [play("5-5")] });
  server.answers["POST /api/games/7F3AKM/moves"] = [
    409,
    { error: { code: "OUT_OF_TURN", message: "x" } },
  ];
  const button = await screen.findByRole("button", { name: "Play 5-5" });
  server.answers["GET /api/games/7F3AKM"] = [
    200,
    { ...GAME, version: 13, view: { ...VIEW, to_act: 0 } },
  ];
  await user.click(button);
  expect((await screen.findByRole("alert")).textContent).toContain("already moved on");
  expect(await screen.findByText("Waiting for bob to lead.")).toBeTruthy();
});

const LOBBY: Partial<Game> = { status: "WAITING", version: null, view: null };

test("somebody with the link picks a seat", async () => {
  const { user, server } = show({}, { ...LOBBY, seats: SEATS.slice(0, 1) });
  server.answers["POST /api/games/7F3AKM/join"] = [
    200,
    { ...GAME, ...LOBBY, seats: SEATS.slice(0, 2) },
  ];
  const east = await screen.findByRole("region", { name: "East" });
  await user.click(within(east).getByRole("button", { name: "Sit here" }));
  expect(await within(east).findByText("alice (you)")).toBeTruthy();
  expect(server.sent.find((s) => s.call.endsWith("/join"))?.body).toEqual({ seat: 1 });
});

test("one press fills the empty seats with bots", async () => {
  const { user, server } = show({}, { ...LOBBY, seats: SEATS.slice(0, 2) });
  server.answers["POST /api/games/7F3AKM/bots"] = [
    201,
    { ...GAME, view: { ...VIEW, legal_moves: [play("6-4")] } },
  ];
  await user.click(await screen.findByRole("button", { name: "Fill the empty seats with bots" }));
  expect(await screen.findByText("Your turn to lead.")).toBeTruthy();
  expect(server.sent.filter((s) => s.call.endsWith("/bots")).map((s) => s.body)).toEqual([
    { seat: 2 },
    { seat: 3 },
  ]);
});

test.each([
  [404, "No such table"],
  [403, "Not your table"],
  [500, "Cannot reach the server"],
])("a game answered with %i says %s", async (status, title) => {
  const { server } = show({});
  server.answers["GET /api/games/7F3AKM"] = [status, { error: { code: "X", message: "x" } }];
  expect(await screen.findByRole("heading", { name: title }, { timeout: 5000 })).toBeTruthy();
});

test("a game that the site cannot show says so, in play or finished", async () => {
  const spades = { ...GAME, kind: "spades", house_rules: { deck: "standard" } };
  const text = /7F3AKM is a game of spades, which this site cannot show yet/;
  const says = () => screen.findByText((_, el) => el?.tagName === "P" && text.test(el.textContent));
  const answers = { "GET /api/players/me": ALICE, "GET /api/players/me/games": NO_GAMES };
  serve({ ...answers, "GET /api/games/7F3AKM": [200, spades] });
  open("/games/7F3AKM");
  expect(await says()).toBeTruthy();
  cleanup();
  serve({ ...answers, "GET /api/games/7F3AKM/review": [200, { ...spades, hands: [] }] });
  open("/games/7F3AKM/review");
  expect(await says()).toBeTruthy();
});
