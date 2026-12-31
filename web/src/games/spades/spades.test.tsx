import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ALICE, NO_GAMES, open, serve } from "../../test-app";
import { cardName, inOrder } from "./cards";
import { newsBetween } from "./news";
import recorded from "./recorded-game.json";
import { stepsBetween } from "./steps";
import type { Game, Move, ReviewedHand, View } from "./types";

// Written by tests/web/recorded_games.py: every view East had of a whole game, and its review.
const { views: VIEWS, review: HANDS } = recorded as unknown as {
  views: View[];
  review: ReviewedHand[];
};

const GAME: Game = {
  game_id: "7F3AKM",
  kind: "spades",
  status: "ACTIVE",
  visibility: "public",
  review_visibility: "public",
  seats: ["bob", "alice", "carol", "dave"].map((username, seat) => ({
    seat,
    player_id: `p${seat}`,
    username,
    is_bot: false,
  })),
  seat_count: 4,
  allow_bots: false,
  house_rules: {
    points_to_win: 100,
    nil: true,
    bags_per_penalty: 10,
    bag_penalty: 100,
    losing_score: -100,
    deck: "jokers_and_deuces",
    lowest_club_leads: false,
    blind_nil_behind: null,
  },
  version: 12,
  view: null,
};

const find = (holds: (view: View) => boolean) => VIEWS.find(holds) as View;
const BIDDING = find((view) => view.phase === "BIDDING" && view.to_act === view.seat);
const PLAYING = find((view) => view.phase === "PLAYING" && view.to_act === view.seat);

function show(view: View, moves: Move[] = []) {
  const game = { ...GAME, view: { ...view, legal_moves: moves } };
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "GET /api/games/7F3AKM": [200, game],
    "GET /api/games/7F3AKM/review": [200, { ...GAME, hands: HANDS }],
    "POST /api/games/7F3AKM/moves": [
      200,
      { ...game, version: 13, view: { ...view, to_act: 2, legal_moves: [] } },
    ],
  });
  return {
    user: open("/games/7F3AKM"),
    moves: () => server.sent.filter((s) => s.call.endsWith("/moves")).map((s) => s.body),
  };
}

const card = (name: string): Move => ({ kind: "PLAY_CARD", card: name });

test("missed moves come back one at a time, as they were", () => {
  for (const [from, before] of VIEWS.entries()) {
    for (let to = from + 1; to < Math.min(VIEWS.length, from + 9); to += 1) {
      const after = VIEWS[to] as View;
      const steps = stepsBetween(before, after, GAME);
      expect(steps.at(-1)).toBe(after);
      // The server deals as it ends a hand. Here the last trick is seen first.
      const shown = steps.filter((view) => view.phase !== "PLAYING" || view.to_act !== null);
      expect(shown.map(summary), `from ${from} to ${to}`).toEqual(
        VIEWS.slice(from + 1, to + 1).map(summary),
      );
    }
  }
});

/** Without what only the end of a hand changes, which a step before it cannot know. */
function summary({ last_hand: _, scores: __, ...rest }: View) {
  return { ...rest, hand: rest.hand && [...rest.hand].sort() };
}

test("nil, broken spades and each hand are told once, and the result last", () => {
  const steps = VIEWS.slice(1).flatMap((after, i) => stepsBetween(VIEWS[i] as View, after, GAME));
  const told = [VIEWS[0] as View, ...steps].flatMap((view, i, all) => {
    const next = all[i + 1];
    return next ? (newsBetween(view, next, GAME) ?? []) : [];
  });
  const count = (title: RegExp) => told.filter((news) => title.test(news.title)).length;
  const nils = HANDS.flatMap((hand) => hand.bids).filter((bid) => bid.tricks === 0);
  expect(count(/^Nil$/)).toBe(nils.length);
  expect(count(/^Spades broken$/)).toBe(HANDS.length);
  // The game's last hand is told as its result.
  expect(count(/^(Bid made|Set)$/)).toBe(HANDS.length - 1);
  expect(told.filter((news) => news.isResult)).toEqual([told.at(-1)]);
});

test("the end of a hand is told for both sides, with what their bags cost", () => {
  const before = VIEWS.findLast((view) => view.phase === "PLAYING") as View;
  const result = { bid_points: 0, nil_points: 0, bags: 0, penalty: 0, points: 0 };
  const end = (east_west: object, north_south: object, bids = HANDS[0]?.bids ?? []) => {
    const hand = { ...(HANDS[0] as ReviewedHand), bids };
    const results = {
      east_west: { ...result, ...east_west },
      north_south: { ...result, ...north_south },
    };
    const news = newsBetween(
      before,
      { ...before, phase: "BIDDING", last_hand: { ...hand, results } },
      GAME,
    );
    return news && [news.title, news.detail, news.tone];
  };
  expect(end({ bid_points: 30, bags: 5, points: 35 }, { bid_points: -50, points: -50 })).toEqual([
    "Bid made",
    "+35 for us, -50 for them",
    "good",
  ]);
  expect(
    end({ bid_points: 30, bags: 5, penalty: -100, points: -65 }, { bid_points: 20, points: 20 }),
  ).toEqual(["Bid made", "-65 for us, +20 for them. Bags cost us 100", "bad"]);
  const nils = [0, 1, 2, 3].map((seat) => ({
    seat,
    tricks: seat % 2 === 1 ? 0 : 4,
    blind: false,
  }));
  expect(end({ nil_points: 200, points: 200 }, { bid_points: 80, points: 80 }, nils)?.[0]).toBe(
    "Nil made",
  );
});

test("a hand is laid out by suit, with whatever is a spade in this deck among the spades", () => {
  const held = ["3D", "2D", "AS", "TH", "BJ", "2S", "KH", "4C", "LJ", "KS"];
  const order = (deck: Game["house_rules"]["deck"]) => inOrder(held, deck).join(" ");
  expect(order("jokers_and_deuces")).toBe("BJ LJ 2D 2S AS KS KH TH 4C 3D");
  expect(order("jokers")).toBe("BJ LJ 2S AS KS KH TH 4C 3D 2D");
  expect(inOrder(["2S", "AS", "2D"], "standard")).toEqual(["AS", "2S", "2D"]);
  expect(["QS", "TH", "2D", "BJ"].map(cardName)).toEqual([
    "queen of spades",
    "10 of hearts",
    "2 of diamonds",
    "big joker",
  ]);
});

test("a bid is picked and then made, and nil is explained", async () => {
  const bids = Array.from(
    { length: 14 },
    (_, tricks): Move => ({
      kind: "BID",
      tricks,
      blind: false,
    }),
  );
  const { user, moves } = show(BIDDING, bids);
  await user.click(await screen.findByRole("button", { name: "Nil" }));
  expect(screen.getByText(/100 points if you take no tricks/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "4" }));
  expect(moves()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Bid 4" }));
  expect(moves()).toEqual([{ kind: "BID", tricks: 4, blind: false }]);
});

const HIDDEN: View = { ...BIDDING, hand: null, hand_is_hidden: true };
const LOOK: Move = { kind: "LOOK" };
const BLIND_NIL: Move = { kind: "BID", tricks: 0, blind: true };

test("a hand stays face down until its player looks or bids blind nil", async () => {
  const { user, moves } = show(HIDDEN, [LOOK, BLIND_NIL]);
  expect(await screen.findByRole("img", { name: "13 cards, face down" })).toBeTruthy();
  expect(screen.queryByRole("group", { name: "Cards" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Look at my hand" }));
  expect(screen.getByText(/you can no longer bid blind nil/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Blind nil" }));
  expect(screen.getByText(/200 points if you take no tricks/)).toBeTruthy();
  expect(moves()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Bid blind nil" }));
  expect(moves()).toEqual([BLIND_NIL]);
});

test("a hand that is face down says why, before its player's turn", async () => {
  show({ ...HIDDEN, to_act: (HIDDEN.seat + 3) % 4 });
  expect(await screen.findByText(/your hand stays face down until it is your turn/)).toBeTruthy();
});

test("others' bids are seen one at a time from behind a hidden hand, and looking is seen at once", () => {
  const bid = (seat: number, tricks: number, blind = false) => ({ seat, tricks, blind });
  const before = { ...HIDDEN, bids: [], to_act: 2 };
  const after = { ...HIDDEN, bids: [bid(2, 3), bid(3, 0, true)], to_act: 0 };
  const steps = stepsBetween(before, after, GAME);
  expect(steps.map(({ bids, hand_is_hidden }) => [bids.length, hand_is_hidden])).toEqual([
    [1, true],
    [2, true],
  ]);
  expect(newsBetween(steps[0] as View, after, GAME)).toMatchObject({
    title: "Blind nil",
    detail: expect.stringMatching(/bid to take no tricks, without looking$/),
  });
  const seen = { ...after, hand: BIDDING.hand, hand_is_hidden: false };
  expect(stepsBetween(before, seen, GAME)).toEqual([seen]);
});

test("cards go by their names, and only one that can be played is", async () => {
  const [first, second, ...rest] = PLAYING.hand as [string, string, ...string[]];
  const { user, moves } = show(PLAYING, [card(first), card(second)]);
  const cards = within(await screen.findByRole("group", { name: "Cards" }));
  expect(cards.getAllByRole("button")).toHaveLength(13);
  await user.click(cards.getByRole("button", { name: cardName(rest[0] as string) }));
  expect(screen.queryByRole("button", { name: /^Play / })).toBeNull();
  await user.click(cards.getByRole("button", { name: cardName(second) }));
  await user.click(screen.getByRole("button", { name: `Play ${cardName(second)}` }));
  expect(moves()).toEqual([card(second)]);
});

test("a finished game can be reviewed, with the score as each hand ended", async () => {
  show(VIEWS.at(-1) as View);
  const user = open("/games/7F3AKM/review?hand=1&trick=13");
  const { scores } = HANDS[1] as ReviewedHand;
  const row = async () => (await screen.findByRole("row", { name: /bob & carol/ })).textContent;
  expect(await row()).toContain(`${scores.north_south.points}${scores.north_south.bags}/10`);
  await user.click(screen.getByRole("switch", { name: /Show all hands/ }));
  expect(screen.getAllByRole("list", { name: /'s cards$/ })).toHaveLength(4);
});
