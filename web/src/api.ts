/** The API, reached through this site's own origin (DESIGN.md §11.2). */

export interface Player {
  player_id: string;
  username: string;
}

export interface GameSummary {
  game_id: string;
  /** Which game is played there. */
  kind: string;
  status: "WAITING" | "ACTIVE" | "COMPLETE";
  seat: number;
  is_my_turn: boolean;
  version: number | null;
}

/** Every game that is not finished counts as active, even one still waiting for players. */
export type Which = "active" | "finished";

/** A game with enough to recognise it by. */
export interface GameEntry extends GameSummary {
  seats: Seated[];
  seat_count: number;
  /** In whatever the game counts, such as marks. `null` until the game is dealt. */
  scores: BySide | null;
}

export interface PageOfGames {
  games: GameEntry[];
  /** Counted from 1. One past the end is answered with the last. */
  page: number;
  pages: number;
  total: number;
}

export interface Seated {
  seat: number;
  player_id: string;
  username: string;
  is_bot: boolean;
}

export interface RuleSet<Rules = unknown> {
  rule_set_id: string;
  name: string;
  /** Which game it is for. */
  kind: string;
  house_rules: Rules;
  /** Everybody has it, and nobody can change it. */
  prebuilt: boolean;
}

/** Who may sit down: anybody with the code, or only people who are invited. */
export type Visibility = "public" | "invite_only";

/** Who may look back through the game once it is finished: anybody, or only those who played. */
export type ReviewVisibility = "public" | "private";

/** Somebody, but not a bot, who can be invited to a table. */
export interface Person {
  player_id: string;
  username: string;
}

export interface NewGame {
  kind: string;
  /** Without one, the server's own default. */
  rule_set_id: string | undefined;
  visibility: Visibility;
  review_visibility: ReviewVisibility;
  /** Usernames. */
  invites: string[];
}

/** What is the same in every game. A game's own types, in `games/`, say what the rest is. */
export interface Game<Shown extends View = View, Rules = unknown> {
  game_id: string;
  kind: string;
  status: "WAITING" | "ACTIVE" | "COMPLETE";
  visibility: Visibility;
  review_visibility: ReviewVisibility;
  seats: Seated[];
  seat_count: number;
  allow_bots: boolean;
  house_rules: Rules;
  /** Both `null` until the game is dealt, and always for somebody without a seat. */
  version: number | null;
  view: Shown | null;
}

/** Partners sit opposite, so a side goes by its seats. */
export type BySide<Each = number> = Record<"north_south" | "east_west", Each>;

/** What one player may see of a game: the output of `project()` in its engine. */
export interface View {
  phase: string;
  seat: number;
  dealer: number | null;
  to_act: number | null;
  current_trick: { plays: unknown[] } | null;
  completed_tricks: unknown[];
  legal_moves: Move[];
}

/** Only ever one the server offered in `legal_moves`, sent back as it came. */
export interface Move {
  kind: string;
}

/** A table that the player has been asked to join. */
export interface Invitation extends Game {
  invited_by: string;
}

/** A finished game, for anybody to look back through. */
export interface GameReview<Hand = unknown, Rules = unknown>
  extends Pick<Game<View, Rules>, "game_id" | "kind" | "seats" | "seat_count" | "house_rules"> {
  hands: Hand[];
}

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

const ruleSetPath = (id: string) => `/players/me/rule-sets/${encodeURIComponent(id)}`;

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
  /** `myGames`, with the game being shown if it is newer than `version`. */
  updates: (id: string, version: number | null) =>
    request<{ games: GameSummary[]; changed: Game | null }>(
      "GET",
      `/players/me/games?watching=${encodeURIComponent(id)}${version === null ? "" : `&version=${version}`}`,
    ),
  pageOfGames: (which: Which, page: number, size: number) =>
    request<PageOfGames>("GET", `/players/me/games/${which}?page=${page}&size=${size}`),
  /** In the first seat. They are all the same until somebody else sits down. */
  createGame: (game: NewGame) => request<Game>("POST", "/games", { seat: 0, ...game }),
  searchPlayers: (search: string) =>
    request<{ players: Person[] }>("GET", `/players?search=${encodeURIComponent(search)}`).then(
      (r) => r.players,
    ),
  invitations: () =>
    request<{ games: Invitation[] }>("GET", "/players/me/invites").then((r) => r.games),
  invited: (id: string) =>
    request<{ invites: Person[] }>("GET", `${gamePath(id)}/invites`).then((r) => r.invites),
  invite: (id: string, username: string) =>
    request<Person>("POST", `${gamePath(id)}/invites`, { username }),
  /** By somebody at the table, or by the person invited, to decline. */
  removeInvite: (id: string, playerId: string) =>
    request<void>("DELETE", `${gamePath(id)}/invites/${encodeURIComponent(playerId)}`),
  ruleChoices: (kind: string) => request<unknown>("GET", `/house-rules?kind=${kind}`),
  ruleSets: () =>
    request<{ rule_sets: RuleSet[] }>("GET", "/players/me/rule-sets").then((r) => r.rule_sets),
  createRuleSet: (kind: string, name: string, house_rules: unknown) =>
    request<RuleSet>("POST", "/players/me/rule-sets", { kind, name, house_rules }),
  replaceRuleSet: (id: string, name: string, house_rules: unknown) =>
    request<RuleSet>("PUT", ruleSetPath(id), { name, house_rules }),
  deleteRuleSet: (id: string) => request<void>("DELETE", ruleSetPath(id)),
  game: (id: string) => request<Game>("GET", gamePath(id)),
  /** Everybody's hands, which the server gives only once the game is over. */
  review: (id: string) => request<GameReview>("GET", `${gamePath(id)}/review`),
  join: (id: string, seat: number) => request<Game>("POST", `${gamePath(id)}/join`, { seat }),
  addBot: (id: string, seat: number) => request<Game>("POST", `${gamePath(id)}/bots`, { seat }),
  /** `version` is the one the move was chosen at, so that pressing twice counts once. */
  move: (id: string, version: number, move: Move) =>
    request<Game>("POST", `${gamePath(id)}/moves`, move, { "Idempotency-Key": `web-${version}` }),
};
