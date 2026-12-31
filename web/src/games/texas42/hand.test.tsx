import { cleanup, fireEvent, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { arrange } from "../../game/arrangement";
import { turned } from "./Tile";
import { play, show } from "./test-table";

const tiles = () =>
  Array.from(document.querySelectorAll('[aria-label="Tiles"] button'), (tile) =>
    tile.getAttribute("aria-label"),
  );
/** How many pips are on the upper half of a tile, which is 100 high. */
const pipsOn = (name: string) =>
  Array.from(screen.getByRole("button", { name }).querySelectorAll("circle")).filter(
    (pip) => Number(pip.getAttribute("cy")) < 50,
  ).length;

test("a layout lasts for its own hand, whatever has been played from it", () => {
  const layout = ["1-3", "5-5", "4-6"];
  expect(arrange(["6-4", "5-5", "3-1"], layout, turned)).toEqual(layout);
  expect(arrange(["6-4", "3-1"], layout, turned)).toEqual(["1-3", "4-6"]);
  // One tile the same, by chance, in the next deal.
  expect(arrange(["6-4", "2-2", "2-1"], layout, turned)).toEqual(["6-4", "2-2", "2-1"]);
});

test("double-clicking a tile turns it round, and it is still played by its own name", async () => {
  const { user, moves } = show({ legal_moves: [play("6-4"), play("3-1")] });
  const tile = await screen.findByRole("button", { name: "3-1" });
  expect(pipsOn("3-1")).toBe(3);
  await user.dblClick(tile);
  expect(pipsOn("3-1")).toBe(1);
  await user.click(screen.getByRole("button", { name: "Play 3-1" }));
  expect(moves()[0]?.body).toEqual(play("3-1"));
});

test("two tiles pressed one after the other are not a double-click", async () => {
  const { user } = show({ legal_moves: [play("6-4"), play("3-1")] });
  await user.click(await screen.findByRole("button", { name: "6-4" }));
  await user.click(screen.getByRole("button", { name: "3-1" }));
  expect([pipsOn("6-4"), pipsOn("3-1")]).toEqual([6, 3]);
});

test("the hand can be laid out while waiting, by keyboard too, and stays that way", async () => {
  const { user } = show({ to_act: 2 });
  const tile = await screen.findByRole("button", { name: "6-4" });
  tile.focus();
  await user.keyboard("{Shift>}{ArrowRight}{ArrowRight}{ArrowRight}{/Shift}f");
  expect(tiles()).toEqual(["5-5", "3-1", "6-4"]);
  expect(document.activeElement).toBe(tile);
  expect(pipsOn("6-4")).toBe(4);

  cleanup();
  show({ to_act: 2 });
  await screen.findByRole("button", { name: "6-4" });
  expect(tiles()).toEqual(["5-5", "3-1", "6-4"]);
  expect(pipsOn("6-4")).toBe(4);
});

/** jsdom lays nothing out, so here everything is everywhere, the middle of the table included. */
async function dragToTheTable(name: string) {
  const everywhere = { left: 0, top: 0, right: 999, bottom: 999 } as DOMRect;
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(everywhere);
  const tile = await screen.findByRole("button", { name });
  tile.setPointerCapture = () => {};
  const pointer = { isPrimary: true, button: 0, pointerId: 1 };
  fireEvent.pointerDown(tile, { ...pointer, clientX: 300, clientY: 600 });
  fireEvent.pointerMove(tile, { ...pointer, clientX: 300, clientY: 200 });
  fireEvent.pointerUp(tile, { ...pointer, clientX: 300, clientY: 200 });
  vi.restoreAllMocks();
}

test("a tile dropped on the table is played, with nothing more to press", async () => {
  const { moves } = show({ legal_moves: [play("6-4"), play("3-1")] });
  await dragToTheTable("3-1");
  expect(await screen.findByText("Waiting for bot-one to lead.")).toBeTruthy();
  expect(moves().map((sent) => sent.body)).toEqual([play("3-1")]);
});

test("a tile that can lead as either end still asks which when it is dropped", async () => {
  const { user, moves } = show({ legal_moves: [play("6-4"), play("6-4", 4), play("5-5")] });
  await dragToTheTable("6-4");
  expect(moves()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Play 6-4 as fours" }));
  expect(moves()[0]?.body).toEqual(play("6-4", 4));
});

test("a tile that cannot be played does nothing when it is dropped on the table", async () => {
  const { moves } = show({ legal_moves: [play("6-4")] });
  await dragToTheTable("5-5");
  expect(moves()).toEqual([]);
  expect(tiles()).toEqual(["6-4", "5-5", "3-1"]);
});
