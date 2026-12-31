/** A table in play, for tests of what is on it. */

import { ALICE, open, serve } from "../../test-app";
import type { Game, Move, View } from "./types";

export const SEATS = [
  { seat: 0, player_id: "p0", username: "bob", is_bot: false },
  { seat: 1, player_id: "p1", username: "alice", is_bot: false },
  { seat: 2, player_id: "b1", username: "bot-one", is_bot: true },
  { seat: 3, player_id: "b2", username: "bot-two", is_bot: true },
];

export const VIEW: View = {
  phase: "PLAYING",
  seat: 1,
  dealer: 0,
  to_act: 1,
  marks: { north_south: 2, east_west: 3 },
  bids: [],
  high_bid: { seat: 1, contract: null, points: 32, marks: null },
  pending_bid: null,
  declined_bids: [],
  declarer: 1,
  contract: "standard",
  points_needed: { north_south: 11, east_west: 32 },
  trump: 5,
  hand: ["6-4", "5-5", "3-1"],
  current_trick: { plays: [], declared_suit: null, winner: null, points: null },
  completed_tricks: [],
  last_hand: null,
  legal_moves: [],
};

export const play = (domino: string, declared_suit: number | null = null): Move => ({
  kind: "PLAY_DOMINO",
  domino,
  declared_suit,
});

export const GAME: Game = {
  game_id: "7F3AKM",
  kind: "texas42",
  status: "ACTIVE",
  visibility: "public",
  review_visibility: "public",
  seats: SEATS,
  seat_count: 4,
  allow_bots: true,
  house_rules: {
    enabled_contracts: ["nello", "standard"],
    contract_options: {},
    doubles_are_own_suit: false,
    allow_declared_lead: "never",
    marks_to_win: 7,
  },
  version: 12,
  view: VIEW,
};

export function show(view: Partial<View>, game: Partial<Game> = {}) {
  const now = { ...GAME, view: { ...VIEW, ...view }, ...game };
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": [200, { games: [] }],
    "GET /api/games/7F3AKM": [200, now],
    "POST /api/games/7F3AKM/moves": [
      200,
      { ...now, version: 13, view: { ...now.view, to_act: 2, legal_moves: [] } },
    ],
  });
  const moves = () => server.sent.filter((s) => s.call.endsWith("/moves"));
  return { user: open("/games/7F3AKM"), moves, server };
}
