import { act, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import recorded from "../games/texas42/recorded-games.json";
import type { Game, View } from "../games/texas42/types";
import { ALICE, type Answer, open, serve } from "../test-app";
import { FakeWorker } from "../test-worker";

// "alice" is in seat 1 of every recorded game.
const VIEWS = recorded.standard as unknown as View[];
const at = (index: number): Game => {
  const view = VIEWS[index] as View;
  const mine = view.to_act === view.seat;
  return {
    game_id: "7F3AKM",
    kind: "texas42",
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
    allow_bots: true,
    house_rules: {
      enabled_contracts: ["standard"],
      contract_options: {},
      doubles_are_own_suit: false,
      allow_declared_lead: "never",
      marks_to_win: 7,
    },
    version: index + 1,
    view: { ...view, legal_moves: mine ? [{ kind: "PASS" }] : [] },
  };
};

const LIST = (is_my_turn: boolean, version: number, game_id = "OTHER1"): Answer => [
  200,
  { games: [{ game_id, kind: "texas42", status: "ACTIVE", seat: 1, is_my_turn, version }] },
];

let notes = 0;

beforeEach(() => {
  notes = 0;
  vi.useFakeTimers({ shouldAdvanceTime: true });
  setInterval(() => FakeWorker.tick(), 1_000);
  const node = class {
    gain = {
      setValueAtTime() {},
      linearRampToValueAtTime() {},
      exponentialRampToValueAtTime() {},
    };
    connect = (to: unknown) => to;
    stop() {}
    start() {
      notes += 1;
    }
  };
  vi.stubGlobal("OscillatorNode", node);
  vi.stubGlobal("GainNode", node);
});

afterEach(() => {
  vi.useRealTimers();
});

vi.stubGlobal(
  "AudioContext",
  class {
    state = "running";
    currentTime = 0;
    destination = {};
    resume = async () => {};
  },
);

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

/** Each ding is two notes. */
const dings = () => notes / 2;

function show(game: Game, list: Answer = [200, { games: [] }]) {
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": list,
    "GET /api/games/7F3AKM": [200, game],
  });
  open("/games/7F3AKM");
  return server;
}

const mineAt = VIEWS.findIndex(
  (view, i) =>
    i > 8 && view.to_act === 1 && VIEWS.slice(i - 3, i).every((earlier) => earlier.to_act !== 1),
);
/** Three moves before it is alice's turn. */
const early = mineAt - 3;

test("moves made since the last look are shown one at a time, then the turn", async () => {
  localStorage.setItem("tricksy.ding", "on");
  const { answers } = show(at(early));
  await screen.findByRole("status");
  answers["GET /api/games/7F3AKM"] = [200, at(mineAt)];
  const waiting = () => screen.getByRole("status").textContent ?? "";
  const seen = new Set([waiting()]);
  for (let i = 0; i < 60 && !waiting().includes("Your turn"); i += 1) {
    expect(dings()).toBe(0);
    await wait(100);
    seen.add(waiting());
  }
  expect(seen.size).toBe(4);
  expect(dings()).toBe(1);
  await wait(10_000);
  expect(dings()).toBe(1);
});

test("a trick just taken has its time, even if the next lead arrives at once", async () => {
  const over = VIEWS.findIndex(
    (view) => view.completed_tricks.length > 0 && !view.current_trick?.plays.length,
  );
  const { answers } = show(at(over - 3));
  await screen.findByRole("status");
  answers["GET /api/games/7F3AKM"] = [200, at(over)];
  const isTaken = () => screen.getByRole("status").textContent?.includes("took the trick");
  for (let i = 0; i < 60 && !isTaken(); i += 1) await wait(100);
  answers["GET /api/games/7F3AKM"] = [200, at(over + 1)];
  let time = 0;
  for (; time < 5_000 && isTaken(); time += 100) await wait(100);
  expect(time).toBeGreaterThanOrEqual(1_200);
  expect(time).toBeLessThan(5_000);
});

test("a turn that was already there when the page opened makes no sound", async () => {
  localStorage.setItem("tricksy.ding", "on");
  show(at(mineAt));
  await screen.findByText(/^(.*\. )?Your turn/);
  await wait(5_000);
  expect(dings()).toBe(0);
});

test("there is no sound until it is switched on, and switching it on plays it", async () => {
  const { answers } = show(at(early));
  const button = await screen.findByRole("switch", { name: "Ding when it is my turn" });
  answers["GET /api/games/7F3AKM"] = [200, at(mineAt)];
  await wait(8_000);
  expect(dings()).toBe(0);
  fireEvent.click(button);
  expect(button.getAttribute("aria-checked")).toBe("true");
  expect(dings()).toBe(1);
  expect(localStorage.getItem("tricksy.ding")).toBe("on");
});

test("another game's turn dings and shows in the title", async () => {
  localStorage.setItem("tricksy.ding", "on");
  const { answers } = show(at(early), LIST(false, 4));
  await screen.findByRole("status");
  await wait(3_000);
  expect(document.title).toBe("7F3AKM - The Tricks Parlor");
  answers["GET /api/players/me/games"] = LIST(true, 5);
  await wait(12_000);
  expect(dings()).toBe(1);
  const titles = new Set<string>();
  for (let i = 0; i < 4; i += 1) {
    titles.add(document.title);
    await wait(1_000);
  }
  expect([...titles].sort()).toEqual(["7F3AKM - The Tricks Parlor", "● Your turn"]);
});

test("a turn that another tab has dinged for is not dinged for again", async () => {
  localStorage.setItem("tricksy.ding", "on");
  localStorage.setItem("tricksy.dinged", "OTHER1:5");
  const { answers } = show(at(early), LIST(false, 4));
  await screen.findByRole("status");
  answers["GET /api/players/me/games"] = LIST(true, 5);
  await wait(12_000);
  expect(dings()).toBe(0);
});

test("an open game is kept up to date by the one request that lists the games", async () => {
  const { answers, sent } = show(at(early));
  await screen.findByRole("status");
  await wait(1_000);
  sent.length = 0;
  answers["GET /api/games/7F3AKM"] = [200, at(early + 1)];
  await wait(10_000);
  const asked = sent.map((s) => s.call);
  expect(asked.length).toBeGreaterThanOrEqual(4);
  expect(asked.length).toBeLessThanOrEqual(6);
  // It says what it has, so as not to be sent that again.
  const watching = "GET /api/players/me/games?watching=7F3AKM&version=";
  expect(new Set(asked)).toEqual(new Set([`${watching}${early + 1}`, `${watching}${early + 2}`]));
});

test("an open game that has gone quiet is asked after less often", async () => {
  const { sent } = show(at(early));
  await screen.findByRole("status");
  await wait(125_000);
  sent.length = 0;
  await wait(60_000);
  expect(sent.length).toBeGreaterThanOrEqual(5);
  expect(sent.length).toBeLessThanOrEqual(7);
});
