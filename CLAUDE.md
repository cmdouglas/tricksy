# CLAUDE.md

Guidance for working in this repository. Keep it short: only what somebody needs to know before
changing something. What was built, when and why goes in [HISTORY.md](HISTORY.md).

## What this is

Tricksy is a server-authoritative, asynchronous server for trick-taking games, played over minutes or
hours rather than in real time. One game ships, **Texas 42**, the partnership domino game, with six
contracts: standard, nello, nello_low, sevens, plunge and splash. A second, spades, is being added. People
play from a CLI or a website, against each other or bots.

Design priorities, in order: correct rules, no leakage of hidden information (hands, undealt tiles) to
the wrong player, and support for long-running asynchronous play. Real-time speed is not a concern.

- [DESIGN.md](DESIGN.md): architecture, data model and resolved rule questions. The authority on intent.
- [ROADMAP.md](ROADMAP.md): each phase's steps and exit criteria.
- [HISTORY.md](HISTORY.md): how each phase was built, and the bugs found. Not needed for most work.
- [README.md](README.md): running it locally, and deploying it.

**Status**: everything is built except hardening (Phase 7, which includes login rate limiting) and a second
game, spades (Phase 9, DESIGN.md §15), which people and bots can play, but which the
website offers only after `?spades=on`. The AWS stack in `infra/`, website included, is written but has never been deployed.

## Layout

```
src/tricksy/
    games/texas42/   the rules engine: pure, and the only place rules live
    games/spades/    the same for spades. The two may not import each other
    storage/         DynamoDB: event log, materialized state, lobby, accounts, invites, rule sets
    api/             FastAPI app, run on Lambda through Mangum
    cli/             command-line client of the API
    notifications/   stream handler and email: invitations at once, turns after ten minutes
    bots/            how a bot chooses a move, given only a player's view
    runner/          takes the bots' turns, as a client of the API
web/                 the website: React and TypeScript, a client of the API
infra/               the AWS stack, in CDK
tests/               mirrors src/tricksy/, plus infra/ and web/ (records games for the site's tests)
```

A move's path: `POST /games/{id}/moves` -> `_submit` in `api/app.py` -> the engine's `apply_move` ->
`repository.append` (events and new state in one transaction) -> the table's stream -> the notifier and
the bot runner. Every client reads the game through the engine's `project()`.

Each layer has a table of games by `kind`: `ENGINES` (`games/registry.py`), `CODECS` (`storage/codecs/`),
`KINDS` (`api/kinds/`, and others in `cli/kinds/` and `web/src/games/`) and `BOTS` (`bots/`). What differs between games goes behind those.

## Invariants

These are the rules that keep the design working. Breaking one is a design change, not a detail.

1. **The engine is pure.** Nothing under `tricksy.games` may do I/O, import boto3, or import from
   `tricksy.storage`, `tricksy.api`, `tricksy.cli` or `tricksy.bots`. It takes a state plus a proposed move and
   returns a new state or raises. Randomness is injected (`rng: Random`), never ambient. Stated
   over the whole `games` package, not just `texas42`, so a second engine inherits the rule.
2. **State is immutable.** State types are frozen dataclasses and functions return new state.
   Never mutate in place, so replay, caching and comparison stay sound.
3. **Rule variants are per-game data, never globals.** Anything that differs between rule sets
   lives on `HouseRules` and is threaded through as an argument. Two games under different variants
   must score and replay correctly in the same process. This includes each contract's own terms:
   a bid minimum belongs in `contract_options` (DESIGN.md §5.1), never as a class attribute on the
   registered contract, because that singleton is shared by every game in the process.
4. **Contracts are registered, not switched on.** Behaviour that differs between standard, nello,
   plunge, sevens and splash goes behind the `Contract` protocol in `contracts/`. Do not add
   `if contract == "nello"` branches to the bidding or trick code.
5. **Hidden information has exactly one gate.** `projection.project()` is the only thing that
   decides what a player may see, and `projection.review()` beside it once the game is over. No handler or client may hand out anything else, and nothing
   may re-declare the projected shape - a response model mirroring it would be a second
   definition free to drift from the gate, so `GameResponse.view` passes it through opaquely.
   `tests/api/test_moves.py` sweeps every response of a whole game to prove nothing leaks at the
   wire, not just at `project()`.
6. **Events are the persistence contract.** The dataclasses in `events.py` are what gets written to
   DynamoDB. Changing a field is a data migration, so treat their shape as an interface.

## Need to know

By area. Each of these has caught somebody out, or would fail quietly.

**Rules engine**
- A hand usually ends before its seventh trick, once it is decided: `Contract.score_hand` returns `None`
  until then. Never assume seven tricks or 28 plays.
- `hand.contract` is `None` while the auction's winner is still choosing.
- **Nothing in the view may hint at a bidder's intentions** before the contract is named (DESIGN.md §12).
- `_deal_hand` must call `rng.shuffle` exactly once per hand and slice in `Seat` order. Replay depends on
  it, and would otherwise rebuild a different game without raising.
- `GameState.last_hand` reuses the current hand's 28 tiles, so a leakage test must check it separately.
- Not every contract follows suit: in sevens everybody must play their closest tile to seven, leading too.
- `review.py` reads a finished game's log without judging it, so that a corrected rule does not lock old games
  out. Do not have it use `replay()` or `legal_plays`.
- An option's range goes in the contract's `option_limits()`, which clients are shown, not in
  `validate_options`.
- A new contract also needs entries in `_MADE` (`rules.py`) and `PLAYOUTS` (`heuristics.py`) in
  `bots/texas42/`.

**What is stored or sent**
- Outside those tables of games and what they hold, do not import an engine or branch on `kind`
  (`tests/test_kinds.py` checks the first).
- A game missing from `BOTS` is one whose tables take no bots (`create_game` sees to it). Missing from any other
  table, it fails a test.
- Storage functions that take `kind` default to 42, for tests. A caller must pass the table's own: an event in the
  log does not say which game it is from.
- A field added to stored state needs a default when decoded, since older items lack it.
- The table is declared twice, in `storage/schema.py` and `infra/stack.py`; a parity test compares them.
- Reads that decide something (`get_state`, `get_lobby`, `get_rule_set`, `find_request`,
  `player_for_token`) must stay strongly consistent. No local test can catch a stale one.
- `storage/codecs/` and `projection.py` have separate encoders on purpose: a storage format and a client's view.
- `lobby._player_game_put` is conditional: that is what stops one player taking two seats at once.
- `Lobby.review_visibility` is checked in `review_game`, before any hand is read: a new way to see a finished
  game needs the same check.
- `is_bot` is for showing people. Do not branch on it in the engine, lobby or repository.

**API**
- In spades a player's own hand can be secret from them: `hand` is `null` while `hand_is_hidden`. Do not take a `null` hand
  to mean that none has been dealt.
- `_submit` is the only write path for moves. It checks the idempotency key before the move and again
  after a rejection; both are needed.
- A projected `legal_moves` entry is a valid request body as it stands. Keep it so: every client relies on it.
- `GET /games/open` must be registered before `GET /games/{game_id}`, which would swallow it.
- `POST /password-resets` answers 202 whatever happens, so it never reveals whether an account exists.
- Links in emails come only from `web_url()`, never from the request.

**CLI and website**
- In the CLI, what differs between games is in `cli/kinds/`, one more table by `kind`. All their house-rule flags
  share a parser, so no two games may use the same flag.
- Neither decides any rule: they offer `legal_moves` and send the chosen one back. (`web/src/games/texas42/Tile.tsx`
  works out which tiles are trumps and count, but only to colour them, and `spades/cards.ts` which cards are spades,
  but only to sort them.) The CLI may not import
  the engine, storage or boto3, so its small name tables are deliberate copies.
- On the website, what differs between games is in `web/src/games/<kind>/`, found with `kindNamed()`. Everything else, `web/src/game/`
  included, serves any game: it is given what to draw and say, and a lint rule stops it importing from one.
- Which games the website offers is up to `web/src/games/offered.ts` alone. Do not check it where a game is shown: a
  link or an invitation to a table of spades must work with the switch off.
- The website calls itself "The Tricks Parlor" (`tricksparlor.com`). Tricksy is the project, the CLI and the
  AWS stack, so do not show that name on a page.
- An open game is refreshed by `fetchUpdates` in `queries.ts`, together with the list of games. Do not poll it by
  itself as well: what polling costs grows with every open page.
- Website requests go through `api.ts`, and changes to a game through `useChange` in `queries.ts`, which
  drops an older poll still on its way. The page's CSP allows only its own origin, so bundle every asset.
- The table shows `usePlayback`'s game, which can be behind. Only the latest view has `legal_moves`, so ask
  those whether the player can move, not `to_act`.
- In a hand, an unplayable tile is `aria-disabled`, not `disabled`, because it can still be rearranged. `Turn`
  must not be remounted by a new version, which would drop a tile being dragged.
- `infra/website.py` serves the site on AWS and `web/nginx.conf` everywhere else. Change one and the other
  probably needs it too; a test compares only their headers.
- The rule set form offers what `GET /house-rules` lists. `web/src/games/texas42/rule-words.ts` only names things, and
  the page still works for a contract it does not name.
- A page that an email links to must not use its token until something is pressed: mail scanners open links.

**Notifications, bots and the runner**
- `notifications` may import only `accounts` from storage, and nothing from the engine.
- `notifications_for` reports a turn at every new version, and the runner uses it too. The runner's stream
  filter in `infra/stack.py` wakes it only when `is_my_turn` flips.
- A bot sees only a view. `tricksy.bots` may not import storage, the API, the CLI, or the engine's `game` or
  `projection`.
- Spades bots forecast a nil only as well as the attack on it in `bots/spades/heuristics.py`: weaken that and they bid
  nils they cannot keep.
- The runner's IAM role reaches no `GAME#` item. A new storage call there needs the policy in
  `infra/stack.py` to match.
- Judge a change to how bots play with `tests/bots/<kind>/tournament.py`, and one to bidding with
  `--bids-made` (42) or `--report` (spades) as well. Bots bidding nello and sevens readily and plunge rarely is deliberate (DESIGN.md §13.2).

**Tests**
- Keep stored test games short (`marks_to_win=2`): moto copies the whole table on every transaction, so
  cost grows with the square of the number of moves. `tests/api` drops the table's stream, most of that cost, so a
  test that reads the stream does not belong there.
- moto is not DynamoDB. Real streams drop the type wrapper from empty maps and real indexes lag, so
  anything relying on either needs an integration test.
- After changing what `project()` returns, run `uv run python -m tests.web.recorded_games`.
- Unit tests cannot see layout: check it in `web/e2e/` and by eye. To run those against a stack under
  another name, set `COMPOSE_PROJECT_NAME` and `TRICKSY_WEB_URL`.

## Commands

Requires [uv](https://docs.astral.sh/uv/); Python 3.13 is fetched automatically.

```bash
uv sync --extra dev            # venv + dev tooling
uv run pytest -n auto          # tests, across all cores (excludes the Docker-backed integration suite)
uv run pytest -m integration   # integration tests against a real DynamoDB Local (needs Docker)
uv run mypy                    # strict type check over src and tests
uv run ruff check .            # lint
uv run ruff format .           # format
```

In `web/`: `npm run format`, `npm run check` (lint, format, types), `npm test`, and `npm run e2e`, which
drives the local stack below in a browser. Look at the page as well, at phone and desktop sizes.

`docker compose up --build -d --wait` runs the whole stack at `http://127.0.0.1:8000` (`compose.yaml`,
README.md) and the website at `http://127.0.0.1:8080`: DynamoDB Local with its data on a volume, the
API, the notifier and the bots from one image, and nginx from `web/`. AWS uses neither image.
A new process or environment variable in `infra/stack.py` probably needs adding there too.

Run `pytest`, `mypy`, `ruff check` and `ruff format` before considering a change done; CI runs the
same set, plus the integration suite as its own step. `-n auto` (pytest-xdist) more than halves the
full suite but costs startup time, so leave it off for a single file. Leave it off for `-m
integration` too, where each worker would start its own DynamoDB Local.

`tests/infra/` checks the CloudFormation template with Lambda bundling switched off
(`_helpers.WITHOUT_BUNDLING`), so it needs no Docker and runs in the fast suite. Only
`test_bundle.py` builds the real package. A new infra test should use the `template` fixture rather
than build its own stack.

## Workflow

Small fixes and documentation-only changes (typos, a `CLAUDE.md`/`DESIGN.md`/`ROADMAP.md` update, a
one-line bug fix) can be committed and pushed directly to `main`. Anything larger, and especially
anything that changes production behavior (a new module, a new endpoint, a schema or event-shape
change, anything under `src/`) goes to a branch with a pull request instead.

When a step is finished, mark it done in `ROADMAP.md` and record it in `HISTORY.md`. Add to this file only
a rule that somebody could break without noticing.

## Conventions

- Line length 100, ruff lint rules per `pyproject.toml`, mypy `strict` over both `src` and `tests`.
- Prefer frozen slotted dataclasses and plain functions over classes with behaviour, except for
  the contract strategies, where the protocol is the point.
- `mypy_boto3_*` are dev-only stubs, absent from the Lambda bundle. Import them under
  `if TYPE_CHECKING:` only; `tests/infra/test_bundle.py` fails if a handler needs one at runtime.
- Tests are table-driven or property-based where the input space is enumerable; the engine gets the
  heaviest test investment, since this is where domino implementations go subtly wrong.
- Stubs raise `NotImplementedError("Phase N: <what>")` and have no tests written against them, so a
  green suite always means what it says. There are none at present.
- Contract rule variants (plunge/splash doubles-and-marks minimums, nello doubles handling,
  sevens tie-breaking, all-pass) are resolved and recorded in DESIGN.md §12 - read there before
  assuming a different regional rule.
