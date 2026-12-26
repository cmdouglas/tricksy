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
  version: number | null;
}

export interface Seated {
  seat: number;
  player_id: string;
  username: string;
  is_bot: boolean;
}

export interface HouseRules {
  enabled_contracts: string[];
  contract_options: Record<string, Record<string, number | boolean | string>>;
  doubles_are_own_suit: boolean;
  allow_declared_lead: "never" | "first_trick" | "always";
  marks_to_win: number;
}

export interface Game {
  game_id: string;
  status: "WAITING" | "ACTIVE" | "COMPLETE";
  seats: Seated[];
  seat_count: number;
  allow_bots: boolean;
  house_rules: HouseRules;
  /** Both `null` until the game is dealt, and always for somebody without a seat. */
  version: number | null;
  view: View | null;
}

export type Marks = Record<"north_south" | "east_west", number>;

/** A pass has neither `points` nor `marks`. */
export interface Bid {
  seat: number;
  contract: string | null;
  points: number | null;
  marks: number | null;
}

export interface Trick {
  plays: { seat: number; domino: string }[];
  declared_suit: number | null;
  winner: number | null;
  /** What it was worth, once somebody has taken it. */
  points: number | null;
}

/** What one player may see of a game: the output of `project()` in the engine. */
export interface View {
  phase: "BIDDING" | "DECLARING" | "PLAYING" | "GAME_OVER";
  seat: number;
  dealer: number | null;
  to_act: number | null;
  marks: Marks;
  bids: Bid[];
  high_bid: Bid | null;
  pending_bid: Bid | null;
  declined_bids: Bid[];
  declarer: number | null;
  contract: string | null;
  /** To win the hand. Null until there is a contract, and for one that is not won on points. */
  points_needed: Marks | null;
  trump: number | null;
  hand: string[] | null;
  current_trick: Trick | null;
  completed_tricks: Trick[];
  last_hand: FinishedHand | null;
  legal_moves: Move[];
}

export interface FinishedHand {
  dealer: number;
  bids: Bid[];
  high_bid: Bid;
  declarer: number;
  contract: string;
  points_needed: Marks | null;
  trump: number | null;
  completed_tricks: Trick[];
  marks_won: Marks;
}

/** Only ever one the server offered in `legal_moves`, sent back as it came. */
export type Move =
  | { kind: "BID"; contract: string | null; points: number | null; marks: number | null }
  | { kind: "PASS" }
  | { kind: "CONFIRM_BID"; accept: boolean }
  | { kind: "DECLARE_CONTRACT"; contract: string; trump: number | null }
  | { kind: "PLAY_DOMINO"; domino: string; declared_suit: number | null };

/** A way to reach the player. The site only deals in email, whose `kind` is "email". */
export interface Contact {
  kind: string;
  address: string;
  verified: boolean;
  /** Whether to write there about games. */
  notify: boolean;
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

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  headers: Record<string, string> = {},
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    ...(body !== undefined && {
      headers: { "Content-Type": "application/json", ...headers },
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

const contactPath = (address: string) => `/players/me/contacts/${encodeURIComponent(address)}`;

const gamePath = (id: string) => `/games/${encodeURIComponent(id)}`;

/** What this browser is called in the player's list of signed-in devices. */
const DEVICE = { device_label: "web browser" };

export const api = {
  me: () => request<Player>("GET", "/players/me"),
  register: (who: Credentials) => request<Player>("POST", "/web/players", { ...who, ...DEVICE }),
  signIn: (who: Credentials) => request<Player>("POST", "/web/sessions", { ...who, ...DEVICE }),
  signOut: () => request<void>("DELETE", "/sessions/current"),
  contacts: () =>
    request<{ contacts: Contact[] }>("GET", "/players/me/contacts").then((r) => r.contacts),
  addContact: (address: string) =>
    request<Contact>("POST", "/players/me/contacts", { kind: "email", address }),
  setContactNotify: (address: string, notify: boolean) =>
    request<Contact>("PATCH", contactPath(address), { notify }),
  removeContact: (address: string) => request<void>("DELETE", contactPath(address)),
  sendVerification: (address: string) =>
    request<void>("POST", `${contactPath(address)}/verification`),
  verifyContact: (token: string) => request<void>("POST", "/contacts/verify", { token }),
  requestPasswordReset: (username: string) =>
    request<void>("POST", "/password-resets", { username }),
  resetPassword: (token: string, new_password: string) =>
    request<void>("POST", "/password-resets/confirm", { token, new_password }),
  myGames: () => request<{ games: GameSummary[] }>("GET", "/players/me/games").then((r) => r.games),
  createGame: (seat: number) => request<Game>("POST", "/games", { seat }),
  game: (id: string) => request<Game>("GET", gamePath(id)),
  join: (id: string, seat: number) => request<Game>("POST", `${gamePath(id)}/join`, { seat }),
  addBot: (id: string, seat: number) => request<Game>("POST", `${gamePath(id)}/bots`, { seat }),
  /** `version` is the one the move was chosen at, so that pressing twice counts once. */
  move: (id: string, version: number, move: Move) =>
    request<Game>("POST", `${gamePath(id)}/moves`, move, { "Idempotency-Key": `web-${version}` }),
};
