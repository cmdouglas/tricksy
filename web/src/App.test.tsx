import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { expect, test, vi } from "vitest";
import { App } from "./App";
import { createQueryClient } from "./session";

type Answer = [status: number, body?: unknown];

const ALICE: Answer = [200, { player_id: "p1", username: "alice" }];
const SIGNED_OUT: Answer = [401, { error: { code: "NOT_AUTHENTICATED", message: "no" } }];
const NO_GAMES: Answer = [200, { games: [] }];

/** Answers each `METHOD /path`, and lets a test change an answer or read what was sent. */
function serve(answers: Record<string, Answer>) {
  const sent: { call: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const call = `${init.method} ${url}`;
    sent.push({ call, body: init.body ? JSON.parse(String(init.body)) : undefined });
    const answer = answers[call];
    if (!answer) throw new Error(`nothing answers ${call}`);
    const [status, body] = answer;
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  return { answers, sent };
}

function open(path: string) {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

async function fillIn(user: ReturnType<typeof userEvent.setup>, button: string) {
  await user.type(await screen.findByLabelText("Username"), "alice");
  await user.type(screen.getByLabelText("Password"), "correct-horse");
  await user.click(screen.getByRole("button", { name: button }));
}

test("somebody new creates an account and lands on their games", async () => {
  const server = serve({
    "GET /api/players/me": SIGNED_OUT,
    "POST /api/web/players": [201, ALICE[1]],
    "GET /api/players/me/games": NO_GAMES,
  });
  const user = open("/");
  await user.click(await screen.findByRole("link", { name: "Create an account" }));
  await fillIn(user, "Create account");

  expect(await screen.findByText("You are not in any games yet.")).toBeTruthy();
  expect(screen.getByText("alice")).toBeTruthy();
  expect(server.sent.find((s) => s.call === "POST /api/web/players")?.body).toEqual({
    username: "alice",
    password: "correct-horse",
    device_label: "web browser",
  });
});

test.each([
  [401, "INVALID_CREDENTIALS", "That username and password do not match."],
  [500, "UNKNOWN", "Cannot reach the server. Try again in a moment."],
  [418, "SOMETHING_NEW", "the server's own words"],
])("a sign-in refused with %i %s says why and can be tried again", async (status, code, words) => {
  const server = serve({
    "GET /api/players/me": SIGNED_OUT,
    "POST /api/web/sessions": [status, { error: { code, message: "the server's own words" } }],
    "GET /api/players/me/games": NO_GAMES,
  });
  const user = open("/sign-in");
  await fillIn(user, "Sign in");
  expect((await screen.findByRole("alert")).textContent).toBe(words);

  server.answers["POST /api/web/sessions"] = [201, ALICE[1]];
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { name: "Your games" })).toBeTruthy();
});

test("signing out goes back to the sign-in page", async () => {
  serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": NO_GAMES,
    "DELETE /api/sessions/current": [204],
  });
  const user = open("/");
  await user.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
});

test("being signed out from somewhere else asks to sign in again", async () => {
  serve({ "GET /api/players/me": ALICE, "GET /api/players/me/games": SIGNED_OUT });
  open("/");
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
});

test("the games waiting for you come first", async () => {
  const game = (game_id: string, status: string, is_my_turn = false) => ({
    game_id,
    status,
    seat: 1,
    is_my_turn,
  });
  serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": [
      200,
      {
        games: [
          game("AAAAAA", "COMPLETE"),
          game("BBBBBB", "WAITING"),
          game("CCCCCC", "ACTIVE"),
          game("DDDDDD", "ACTIVE", true),
        ],
      },
    ],
  });
  open("/");
  await screen.findByText("DDDDDD");
  const groups = screen.getAllByRole("heading", { level: 2 });
  expect(groups.map((heading) => heading.textContent)).toEqual([
    "Your turn",
    "Waiting for somebody else",
    "Waiting for players",
    "Finished",
  ]);
  const codes = screen.getAllByRole("listitem").map((row) => within(row).getByText(/^[A-D]{6}$/));
  expect(codes.map((code) => code.textContent)).toEqual(["DDDDDD", "CCCCCC", "BBBBBB", "AAAAAA"]);
});

test("an unknown address says so, signed in or not", async () => {
  serve({ "GET /api/players/me": SIGNED_OUT });
  open("/nowhere");
  expect(await screen.findByText("There is no page here")).toBeTruthy();
});
