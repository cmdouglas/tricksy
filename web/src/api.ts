/** The API, reached through this site's own origin (DESIGN.md §11.2). */

export interface Player {
  player_id: string;
  username: string;
}

export interface GameSummary {
  game_id: string;
  status: "WAITING" | "ACTIVE" | "COMPLETE";
  seat: number;
  is_my_turn: boolean;
}

export interface Credentials {
  username: string;
  password: string;
}

/** The API said no. `code` is its stable name for the reason; `message` is its own words. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!response.ok) throw await errorFrom(response);
  // Nothing to read after a 204.
  return (response.status === 204 ? undefined : await response.json()) as T;
}

async function errorFrom(response: Response): Promise<ApiError> {
  // A proxy that cannot reach the API answers with a page of its own.
  const body = await response.json().catch(() => null);
  return new ApiError(
    response.status,
    body?.error?.code ?? "UNKNOWN",
    body?.error?.message ?? `The server answered ${response.status}.`,
  );
}

/** What this browser is called in the player's list of signed-in devices. */
const DEVICE = { device_label: "web browser" };

export const api = {
  me: () => request<Player>("GET", "/players/me"),
  register: (who: Credentials) => request<Player>("POST", "/web/players", { ...who, ...DEVICE }),
  signIn: (who: Credentials) => request<Player>("POST", "/web/sessions", { ...who, ...DEVICE }),
  signOut: () => request<void>("DELETE", "/sessions/current"),
  myGames: () => request<{ games: GameSummary[] }>("GET", "/players/me/games").then((r) => r.games),
};
