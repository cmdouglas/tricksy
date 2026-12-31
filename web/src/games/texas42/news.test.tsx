import { act, cleanup, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { BySide } from "../../api";
import { FakeWorker } from "../../test-worker";
import { newsBetween } from "./news";
import recorded from "./recorded-games.json";
import { stepsBetween } from "./steps";
import { GAME, show, VIEW } from "./test-table";
import type { FinishedHand, Game, View } from "./types";

const RECORDED = Object.entries(recorded as unknown as Record<string, View[]>);

test.each(RECORDED)("%s: every contract and every hand is told once", (_, views) => {
  const told = views.slice(1).flatMap((after, i) => {
    const before = views[i] as View;
    const steps = [before, ...stepsBetween(before, after)];
    return steps.slice(1).flatMap((step, n) => newsBetween(steps[n] as View, step, GAME) ?? []);
  });
  const hands = new Set(views.flatMap((v) => (v.last_hand ? [JSON.stringify(v.last_hand)] : [])));
  expect(told.filter((news) => news.tone === "neutral")).toHaveLength(hands.size);
  expect(told.filter((news) => news.tone !== "neutral")).toHaveLength(hands.size);
  expect(told.map((news) => news.isResult)).toEqual(told.map((_, i) => i === told.length - 1));
});

const say = (after: Partial<View>, before: Partial<View> = {}) => {
  const news = newsBetween({ ...VIEW, ...before }, { ...VIEW, ...after }, GAME);
  return news && [news.title, news.detail, news.tone];
};

test.each<[Partial<View>, string, string]>([
  [{ trump: 5 }, "fives trump", "You bid 32"],
  [{ trump: null, declarer: 0 }, "no trump", "bob bid 32"],
  [{ trump: null, contract: "nello_low" }, "nello low", "You bid 32"],
  [{ contract: "splash", trump: 5 }, "splash", "You bid 32, fives trump"],
])("a contract is told as it is set", (view, title, detail) => {
  expect(say(view, { phase: "DECLARING" })).toEqual([title, detail, "neutral"]);
});

const won = (north_south: number, east_west: number): BySide => ({ north_south, east_west });
const hand = (declarer: number, marks_won: BySide): FinishedHand => ({
  dealer: 0,
  bids: [],
  high_bid: { seat: declarer, contract: null, points: 32, marks: null },
  declarer,
  contract: "standard",
  points_needed: null,
  trump: 5,
  completed_tricks: [],
  marks_won,
});

// Alice sits East.
test.each([
  [3, won(0, 2), "Bid made", "2 marks for us", "good"],
  [1, won(1, 0), "Set", "1 mark for them", "bad"],
  [0, won(0, 1), "Opponents set", "1 mark for us", "good"],
  [2, won(1, 0), "Opponents made it", "1 mark for them", "bad"],
])("a hand bid by seat %i that gives %o: %s", (declarer, marks, title, detail, tone) => {
  const after = { phase: "BIDDING", last_hand: hand(declarer, marks) } as const;
  expect(say(after)).toEqual([title, detail, tone]);
});

test.each([
  [won(0, 7), "You won", "7 marks to 0", "good"],
  [won(7, 1), "You lost", "1 mark to 7", "bad"],
  [won(7, 0), "Skunked", "0 marks to 7", "bad"],
])("a game that ends %o: %s", (marks, title, detail, tone) => {
  expect(say({ phase: "GAME_OVER", marks })).toEqual([title, detail, tone]);
  expect(say({ phase: "GAME_OVER", marks }, { phase: "GAME_OVER" })).toBeNull();
});

const strokes = () => document.querySelectorAll("td [data-written]").length;

test("marks are strokes until switched off, and that is remembered", async () => {
  const { user } = show({ marks: won(3, 9) });
  // Seven of our nine, then two exclamation points, and all of their three.
  expect(await screen.findByRole("cell", { name: "9" })).toBeTruthy();
  expect(strokes()).toBe(7 + 3);
  expect(document.querySelectorAll("td svg > path")).toHaveLength(2);

  await user.click(screen.getByRole("switch", { name: "Marks as ALL" }));
  expect(screen.getByRole("cell", { name: "9" }).querySelector("svg")).toBeNull();
  cleanup();
  show({ marks: won(3, 9) });
  await screen.findByRole("cell", { name: "9" });
  expect(strokes()).toBe(0);
});

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const onScreen = () => document.querySelector<HTMLElement>("[data-news]")?.dataset.news;
const hide = (hidden: boolean) => {
  vi.spyOn(document, "hidden", "get").mockReturnValue(hidden);
  act(() => void document.dispatchEvent(new Event("visibilitychange")));
};

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  setInterval(() => FakeWorker.tick(), 1_000);
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

/** Opens a recorded game at one of its views, and later has the server at another. */
async function follow(from: number, to: number) {
  const views = RECORDED.find(([name]) => name === "standard")?.[1] as View[];
  const at = (index: number): Partial<Game> => ({
    version: index + 1,
    view: views.at(index) as View,
  });
  const { server } = show({}, at(from));
  await screen.findByRole("heading", { name: /^Game/ });
  return {
    views,
    arrive: () => {
      server.answers["GET /api/games/7F3AKM"] = [200, { ...GAME, ...at(to) }];
    },
  };
}

const standard = RECORDED.find(([name]) => name === "standard")?.[1] as View[];
const endOfHand = standard.findIndex((view) => view.last_hand !== null);

test("the next hand's bids wait until the end of the last has been said", async () => {
  const { arrive } = await follow(endOfHand - 1, endOfHand + 2);
  expect(onScreen()).toBeUndefined();
  arrive();
  for (let i = 0; i < 80 && !onScreen(); i += 1) await wait(100);
  expect(onScreen()).toMatch(/set|made/i);
  const status = () => screen.getByRole("status").textContent;
  const then = status();
  let time = 0;
  for (; time < 6_000 && onScreen(); time += 100) await wait(100);
  // Unless it is alice who bids first, and need not wait.
  if (standard[endOfHand]?.to_act !== 1) expect(time).toBeGreaterThanOrEqual(2_000);
  expect(time).toBeLessThanOrEqual(2_500);
  await wait(200);
  expect(status()).not.toBe(then);
});

test("somebody who was away is told how the game ended, once, when they come back", async () => {
  const last = standard.length - 1;
  const { arrive } = await follow(last - 5, last);
  hide(true);
  arrive();
  await screen.findByRole("heading", { name: /^You (won|lost)$/ }, { timeout: 5_000 });
  await wait(10_000);
  expect(onScreen()).toBeUndefined();
  hide(false);
  expect(onScreen()).toMatch(/^(You won|You lost|Skunked)$/);
  await wait(4_100);
  expect(onScreen()).toBeUndefined();
  hide(true);
  hide(false);
  expect(onScreen()).toBeUndefined();
});

test("a game that was over already is not announced", async () => {
  await follow(standard.length - 1, standard.length - 1);
  expect(onScreen()).toBeUndefined();
});
