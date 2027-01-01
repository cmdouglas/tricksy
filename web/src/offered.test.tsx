/** Spades is only offered to somebody who asks for it in the address (DESIGN.md §15.3). */

import { cleanup, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { GAME } from "./games/texas42/test-table";
import { ALICE, NO_GAMES, open, serve } from "./test-app";

const SPADES_RULES = {
  points_to_win: 500,
  nil: true,
  bags_per_penalty: 10,
  bag_penalty: 100,
  losing_score: null,
  deck: "standard",
  lowest_club_leads: false,
  blind_nil_behind: null,
};
const set = (rule_set_id: string, name: string, kind: string, house_rules: unknown) => ({
  rule_set_id,
  name,
  kind,
  house_rules,
  prebuilt: true,
});
const number = (usual: number | null, minimum: number, maximum: number) => ({
  default: usual,
  minimum,
  maximum,
});

function visit(path: string) {
  const { sent } = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "GET /api/players/me/rule-sets": [
      200,
      {
        rule_sets: [
          set("default", "Default", "texas42", GAME.house_rules),
          set("spades-default", "Default", "spades", SPADES_RULES),
          set("spades-jokers", "Jokers", "spades", { ...SPADES_RULES, deck: "jokers" }),
        ],
      },
    ],
    "GET /api/house-rules?kind=spades": [
      200,
      {
        numbers: {
          points_to_win: number(500, 100, 1000),
          bags_per_penalty: number(10, 5, 20),
          bag_penalty: number(100, 0, 200),
          losing_score: number(null, -1000, -100),
        },
        decks: ["standard", "jokers", "jokers_and_deuces"],
      },
    ],
    "POST /api/players/me/rule-sets": [500, {}],
    "POST /api/games": [500, {}],
  });
  const posted = (path: string) => sent.find((s) => s.call === `POST /api${path}`)?.body;
  return { user: open(path), posted };
}

test("without the switch nothing mentions spades", async () => {
  visit("/games/new");
  expect(await screen.findByRole("option", { name: "Default rules" })).toBeTruthy();
  expect(screen.queryByRole("option", { name: "Jokers rules" })).toBeNull();
  expect(screen.queryByRole("group", { name: "Game" })).toBeNull();
  cleanup();
  visit("/rules");
  expect(await screen.findByRole("heading", { name: "Default" })).toBeTruthy();
  expect(screen.queryByText(/spades/i)).toBeNull();
});

test("the switch works on any page, lasts, and can be put back", async () => {
  visit("/?spades=on");
  await screen.findByRole("heading", { name: "Your games" });
  cleanup();
  visit("/rules");
  expect(await screen.findByRole("heading", { name: "Spades" })).toBeTruthy();
  cleanup();
  visit("/rules?spades=off");
  expect(await screen.findByRole("heading", { name: "Default" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Spades" })).toBeNull();
});

test("a table of spades starts with rules for spades", async () => {
  const { user, posted } = visit("/games/new?spades=on");
  await user.click(await screen.findByRole("radio", { name: "Spades" }));
  await user.selectOptions(screen.getByLabelText("House rules"), "Jokers rules");
  await user.click(screen.getByRole("button", { name: "Start the table" }));
  expect(posted("/games")).toMatchObject({ kind: "spades", rule_set_id: "spades-jokers" });
  // Going back to the other game leaves them behind.
  await user.click(screen.getByRole("radio", { name: "Texas 42" }));
  expect(screen.getByRole("option", { name: "Default rules", selected: true })).toBeTruthy();
});

test("rules for spades can be written, with or without a losing score", async () => {
  const { user, posted } = visit("/rules/new?game=spades");
  await user.type(await screen.findByLabelText("Name"), "Fridays");
  await user.clear(screen.getByLabelText("Points to win"));
  await user.type(screen.getByLabelText("Points to win"), "300");
  await user.selectOptions(screen.getByLabelText("Deck"), "Jokers, 2♠ high");
  await user.selectOptions(screen.getByLabelText("Nil"), "Everybody must bid at least 1");
  await user.type(screen.getByLabelText("Points behind for blind nil"), "100");
  await user.selectOptions(screen.getByLabelText("First lead"), "The lowest club, whoever has it");
  await user.click(screen.getByRole("button", { name: "Save" }));
  const rules = {
    ...SPADES_RULES,
    points_to_win: 300,
    deck: "jokers",
    nil: false,
    lowest_club_leads: true,
    blind_nil_behind: 100,
  };
  expect(posted("/players/me/rule-sets")).toEqual({
    kind: "spades",
    name: "Fridays",
    house_rules: rules,
  });
});
