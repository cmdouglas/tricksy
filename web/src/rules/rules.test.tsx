import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { HouseRules, RuleSet } from "../api";
import { ALICE, type Answer, NO_GAMES, open, serve } from "../test-app";

const RULES: HouseRules = {
  enabled_contracts: ["nello", "plunge", "sevens", "standard"],
  contract_options: {},
  doubles_are_own_suit: false,
  allow_declared_lead: "never",
  marks_to_win: 7,
};
const DEFAULT: RuleSet = {
  rule_set_id: "default",
  name: "Default",
  house_rules: RULES,
  prebuilt: true,
};
const TOURNAMENT: RuleSet = {
  rule_set_id: "tournament",
  name: "Tournament",
  house_rules: { ...RULES, enabled_contracts: ["standard"] },
  prebuilt: true,
};
const MINE: RuleSet = {
  rule_set_id: "r1",
  name: "Thursdays",
  house_rules: { ...RULES, contract_options: { plunge: { minimum_marks: 5 } }, marks_to_win: 3 },
  prebuilt: false,
};
const marks = { default: 1, minimum: 1, maximum: 7 };
const doubles = { default: 4, minimum: 0, maximum: 7 };
const CHOICES: Answer = [
  200,
  {
    most_marks_to_win: 99,
    contracts: [
      { name: "nello", required: false, options: { minimum_marks: marks } },
      {
        name: "plunge",
        required: false,
        options: { minimum_doubles: doubles, minimum_marks: { ...marks, default: 4 } },
      },
      { name: "sevens", required: false, options: { minimum_marks: marks } },
      { name: "standard", required: true, options: {} },
    ],
  },
];
const listed = (...own: RuleSet[]): Answer => [200, { rule_sets: [DEFAULT, TOURNAMENT, ...own] }];

function visit(path: string, answers: Parameters<typeof serve>[0] = {}) {
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "GET /api/players/me/rule-sets": listed(MINE),
    "GET /api/house-rules": CHOICES,
    ...answers,
  });
  return { user: open(path), ...server };
}

const item = async (name: string) =>
  within((await screen.findByRole("heading", { name })).closest("li") as HTMLElement);

test("only the player's own rule sets can be changed or deleted", async () => {
  visit("/rules");
  const mine = await item("Thursdays");
  expect(mine.getByText("First to 3 marks")).toBeTruthy();
  expect(mine.getByText("Plunge: at least 5 marks")).toBeTruthy();
  expect(mine.getByRole("link", { name: "Change Thursdays" })).toBeTruthy();

  const tournament = await item("Tournament");
  expect(tournament.getByText("Special bids: none")).toBeTruthy();
  expect(tournament.queryByRole("link", { name: /Change/ })).toBeNull();
  expect(tournament.queryByRole("button")).toBeNull();
  expect(tournament.getByRole("link", { name: "Copy Tournament" })).toBeTruthy();
});

test("a new rule set starts as the default, and says only what differs from it", async () => {
  const { user, sent, answers } = visit("/rules", {
    "POST /api/players/me/rule-sets": [201, MINE],
  });
  await user.click(await screen.findByRole("link", { name: "New rule set" }));
  await user.type(await screen.findByLabelText("Name"), "  Mondays ");
  await user.click(screen.getByRole("checkbox", { name: "Nello" }));
  const plunge = within(screen.getByRole("group", { name: "Plunge" }));
  await user.clear(plunge.getByLabelText("Fewest marks to bid"));
  await user.type(plunge.getByLabelText("Fewest marks to bid"), "6");
  await user.selectOptions(screen.getByLabelText("Doubles"), "Doubles are a suit of their own");
  await user.selectOptions(screen.getByLabelText("Leading"), "always");

  answers["GET /api/players/me/rule-sets"] = listed(MINE, {
    ...MINE,
    rule_set_id: "r2",
    name: "M",
  });
  await user.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByRole("heading", { name: "M" })).toBeTruthy();
  expect(sent.find((s) => s.call.startsWith("POST"))?.body).toEqual({
    name: "Mondays",
    house_rules: {
      enabled_contracts: ["plunge", "sevens", "standard"],
      contract_options: { plunge: { minimum_marks: 6 } },
      doubles_are_own_suit: true,
      allow_declared_lead: "always",
      marks_to_win: 7,
    },
  });
});

test("saving a rule set as it is changes nothing about it", async () => {
  const { user, sent } = visit("/rules/r1", { "PUT /api/players/me/rule-sets/r1": [200, MINE] });
  await user.click(await screen.findByRole("button", { name: "Save" }));
  expect(await screen.findByRole("heading", { name: "House rules" })).toBeTruthy();
  expect(sent.find((s) => s.call.startsWith("PUT"))?.body).toEqual({
    name: MINE.name,
    house_rules: MINE.house_rules,
  });
});

test("a prebuilt set is copied, not changed, and a name used twice is pointed out", async () => {
  const { user } = visit("/rules/tournament");
  const name = await screen.findByLabelText<HTMLInputElement>("Name");
  expect(name.value).toBe("Copy of Tournament");
  expect(screen.getByRole<HTMLInputElement>("checkbox", { name: "Nello" }).checked).toBe(false);
  expect(screen.queryByText(/already a rule set/)).toBeNull();
  await user.clear(name);
  await user.type(name, "thursdays");
  expect(screen.getByText(/already a rule set/)).toBeTruthy();
});

test("rules that contradict each other are refused in the server's words", async () => {
  const { user } = visit("/rules/r1", {
    "PUT /api/players/me/rule-sets/r1": [
      400,
      { error: { code: "RULES_ERROR", message: "plunge must be at least as hard" } },
    ],
  });
  await user.click(await screen.findByRole("button", { name: "Save" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Plunge must be at least as hard.");
});

test("a rule set that is not there says so", async () => {
  visit("/rules/gone");
  expect(await screen.findByRole("heading", { name: "No such rule set" })).toBeTruthy();
});

test("deleting asks first", async () => {
  const { user, sent, answers } = visit("/rules", {
    "DELETE /api/players/me/rule-sets/r1": [204],
  });
  await user.dblClick(await screen.findByRole("button", { name: "Delete Thursdays" }));
  expect(screen.queryByRole("button", { name: "Yes, delete" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Delete Thursdays" }));
  expect(sent.some((s) => s.call.startsWith("DELETE"))).toBe(false);

  answers["GET /api/players/me/rule-sets"] = listed();
  await user.click(screen.getByRole("button", { name: "Yes, delete" }));
  await expect.poll(() => screen.queryByRole("heading", { name: "Thursdays" })).toBeNull();
  expect(sent.some((s) => s.call.startsWith("DELETE"))).toBe(true);
});

const refused: Answer = [500, {}];

test.each([
  ["the default", listed(MINE), null, { seat: 0, rule_set_id: "default" }],
  ["one's own", listed(MINE), "Thursdays", { seat: 0, rule_set_id: "r1" }],
  ["whatever the server's are, if the list never comes", refused, null, { seat: 0 }],
])("a table starts with %s rules", async (_, sets, choice, body) => {
  const { user, sent } = visit("/", {
    "GET /api/players/me/rule-sets": sets,
    "POST /api/games": [500, {}],
  });
  const rules = await screen.findByLabelText("Rules for the table");
  if (sets !== refused) await screen.findByRole("option", { name: "Tournament rules" });
  if (choice) await user.selectOptions(rules, choice);
  await user.click(screen.getByRole("button", { name: "Start a table" }));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(sent.find((s) => s.call === "POST /api/games")?.body).toEqual(body);
});
