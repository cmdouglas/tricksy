/** The whole app over a stubbed `fetch`, for tests. */

import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App } from "./App";
import { createQueryClient } from "./session";

export type Answer = [status: number, body?: unknown];

export const ALICE: Answer = [200, { player_id: "p1", username: "alice" }];
export const SIGNED_OUT: Answer = [401, { error: { code: "NOT_AUTHENTICATED", message: "no" } }];
export const NO_GAMES: Answer = [200, { games: [] }];

const NO_PAGE = { games: [], page: 1, pages: 1, total: 0 };

/** What the front page asks for, unless a test has something to put there. */
const FRONT_PAGE: Record<string, Answer> = {
  "GET /api/players/me/games/active?page=1&size=10": [200, NO_PAGE],
  "GET /api/players/me/games/finished?page=1&size=10": [200, NO_PAGE],
  "GET /api/players/me/invites": [200, { games: [] }],
};

/** Answers each `METHOD /path`, and lets a test change an answer or read what was sent. */
export function serve(answers: Record<string, Answer>) {
  const sent: { call: string; body: unknown; key: string | null }[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const call = `${init.method} ${url}`;
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    sent.push({ call, body, key: new Headers(init.headers).get("Idempotency-Key") });
    const answer = answers[call] ?? FRONT_PAGE[call];
    if (!answer) throw new Error(`nothing answers ${call}`);
    const [status, content] = answer;
    return new Response(status === 204 ? null : JSON.stringify(content), { status });
  });
  return { answers, sent };
}

export function open(path: string) {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}
