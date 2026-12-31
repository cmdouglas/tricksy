import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { GAME, SEATS, show } from "./games/texas42/test-table";
import { ALICE, type Answer, NO_GAMES, open, serve } from "./test-app";

const RULES = GAME.house_rules;
const set = (rule_set_id: string, name: string, prebuilt: boolean) => ({
  rule_set_id,
  name,
  kind: "texas42",
  house_rules: RULES,
  prebuilt,
});
const DEFAULT = set("default", "Default", true);
const MINE = set("r1", "Thursdays", false);
const listed = (...own: (typeof MINE)[]): Answer => [200, { rule_sets: [DEFAULT, ...own] }];
const BOB = { player_id: "p0", username: "bob" };
const BOBBY = { player_id: "p9", username: "bobby" };
const LOBBY = { ...GAME, status: "WAITING", version: null, view: null, seats: SEATS.slice(1, 2) };
const SEARCH = "GET /api/players?search=bo";

function visit(path: string, answers: Record<string, Answer> = {}) {
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "GET /api/players/me/rule-sets": listed(MINE),
    "GET /api/house-rules?kind=texas42": [200, { most_marks_to_win: 99, contracts: [] }],
    "POST /api/games": [500, {}],
    [SEARCH]: [200, { players: [BOB, BOBBY] }],
    ...answers,
  });
  return { user: open(path), ...server };
}

const USUAL = {
  kind: "texas42",
  seat: 0,
  visibility: "public",
  review_visibility: "public",
  invites: [],
};
const refused: Answer = [500, {}];

test.each([
  ["the default", listed(MINE), null, { ...USUAL, rule_set_id: "default" }],
  ["one's own", listed(MINE), "Thursdays", { ...USUAL, rule_set_id: "r1" }],
  ["whatever the server's are, if the list never comes", refused, null, USUAL],
])("a table starts with %s rules", async (_, sets, choice, body) => {
  const { user, sent } = visit("/", { "GET /api/players/me/rule-sets": sets });
  await user.click(await screen.findByRole("link", { name: "New table" }));
  const rules = await screen.findByLabelText("House rules");
  if (sets !== refused) await screen.findByRole("option", { name: "Thursdays" });
  if (choice) await user.selectOptions(rules, choice);
  await user.click(screen.getByRole("button", { name: "Start the table" }));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(sent.find((s) => s.call === "POST /api/games")?.body).toEqual(body);
});

const radio = (group: string, name: string) =>
  within(screen.getByRole("group", { name: group })).getByRole<HTMLInputElement>("radio", { name });
const REVIEWS = "Who can review it once it is finished";

test("reviews are private at an invite-only table, unless they are said not to be", async () => {
  const { user } = visit("/games/new");
  await screen.findByText("Who can join");
  expect(radio(REVIEWS, "Anybody").checked).toBe(true);
  await user.click(radio("Who can join", "Only people I invite"));
  expect(radio(REVIEWS, "Only the players").checked).toBe(true);
  await user.click(radio(REVIEWS, "Anybody"));
  await user.click(radio("Who can join", "Anybody"));
  await user.click(radio("Who can join", "Only people I invite"));
  expect(radio(REVIEWS, "Anybody").checked).toBe(true);
});

test("people are found by name and invited with the table", async () => {
  const { user, sent, answers } = visit("/games/new");
  const search = await screen.findByRole("searchbox", { name: "Find a player" });
  await user.type(search, "bo{Enter}");
  await user.click(await screen.findByRole("button", { name: "bobby" }));
  expect(screen.queryByRole("list", { name: "Players found" })).toBeNull();

  // Somebody chosen is not offered again, and can be taken off.
  await user.type(search, "bo");
  await user.click(await screen.findByRole("button", { name: "bob" }));
  await user.type(search, "bo");
  expect(await screen.findByText(/^Nobody else to invite/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Do not invite bobby" }));
  expect(sent.some((s) => s.call.startsWith("POST"))).toBe(false);

  answers["POST /api/games"] = [201, LOBBY];
  answers["GET /api/games/7F3AKM"] = [200, LOBBY];
  answers["GET /api/games/7F3AKM/invites"] = [200, { invites: [BOB] }];
  await user.click(screen.getByRole("button", { name: "Start the table" }));
  expect(await screen.findByRole("heading", { name: "Table 7F3AKM" })).toBeTruthy();
  const body = sent.find((s) => s.call === "POST /api/games")?.body;
  expect(body).toEqual({ ...USUAL, rule_set_id: "default", invites: ["bob"] });
});

test("writing a rule set on the way loses nothing, and uses it", async () => {
  const { user, answers } = visit("/games/new");
  await user.click(await screen.findByRole("radio", { name: "Only people I invite" }));
  await user.type(screen.getByRole("searchbox"), "bo");
  await user.click(await screen.findByRole("button", { name: "bob" }));

  await user.click(screen.getByRole("link", { name: "Write a new rule set" }));
  await user.click(await screen.findByRole("link", { name: "Cancel" }));
  expect(await screen.findByRole("button", { name: "Do not invite bob" })).toBeTruthy();

  await user.click(screen.getByRole("link", { name: "Write a new rule set" }));
  await user.type(await screen.findByRole("textbox", { name: "Name" }), "Fridays");
  const fridays = set("r2", "Fridays", false);
  answers["POST /api/players/me/rule-sets"] = [201, fridays];
  answers["GET /api/players/me/rule-sets"] = listed(MINE, fridays);
  await user.click(screen.getByRole("button", { name: "Save" }));
  const rules = await screen.findByLabelText<HTMLSelectElement>("House rules");
  await expect.poll(() => rules.value).toBe("r2");
  expect(radio("Who can join", "Only people I invite").checked).toBe(true);
  expect(screen.getByRole("button", { name: "Do not invite bob" })).toBeTruthy();
});

test("an invitation can be declined from the front page", async () => {
  const invites = "GET /api/players/me/invites";
  const invitation = { ...LOBBY, seats: SEATS.slice(0, 1), invited_by: "bob" };
  const { user, sent, answers } = visit("/", { [invites]: [200, { games: [invitation] }] });
  const row = within((await screen.findByText(/has invited you to/)).closest("li") as HTMLElement);
  expect(row.getByText("3 seats left")).toBeTruthy();
  expect(row.getByRole("link", { name: "Choose a seat" }).getAttribute("href")).toBe(
    "/games/7F3AKM",
  );
  answers["DELETE /api/games/7F3AKM/invites/p1"] = [204];
  answers[invites] = NO_GAMES;
  await user.click(row.getByRole("button", { name: "Decline" }));
  await expect.poll(() => screen.queryByText("Invitations")).toBeNull();
  expect(sent.some((s) => s.call.startsWith("DELETE"))).toBe(true);
});

test("somebody at a table invites people to it, and can take that back", async () => {
  const { user, server } = show({}, {
    ...LOBBY,
    visibility: "invite_only",
    review_visibility: "private",
  } as Partial<typeof GAME>);
  const { answers, sent } = server;
  answers[SEARCH] = [200, { players: [BOB, BOBBY] }];
  answers["GET /api/games/7F3AKM/invites"] = [200, { invites: [BOB] }];
  expect(await screen.findByRole("button", { name: "Do not invite bob" })).toBeTruthy();
  expect(screen.getByText(/only its players can review it/)).toBeTruthy();
  expect(screen.getByText(/works only for people you have invited/)).toBeTruthy();

  await user.type(screen.getByRole("searchbox"), "bo");
  answers["POST /api/games/7F3AKM/invites"] = [201, BOBBY];
  answers["GET /api/games/7F3AKM/invites"] = [200, { invites: [BOBBY, BOB] }];
  const found = within(await screen.findByRole("list", { name: "Players found" }));
  expect(found.getAllByRole("button")).toHaveLength(1);
  await user.click(found.getByRole("button", { name: "bobby" }));
  await screen.findByRole("button", { name: "Do not invite bobby" });
  expect(sent.find((s) => s.call.startsWith("POST"))?.body).toEqual({ username: "bobby" });

  answers["DELETE /api/games/7F3AKM/invites/p0"] = [204];
  answers["GET /api/games/7F3AKM/invites"] = [200, { invites: [BOBBY] }];
  await user.click(screen.getByRole("button", { name: "Do not invite bob" }));
  await expect.poll(() => screen.queryByRole("button", { name: "Do not invite bob" })).toBeNull();
});
