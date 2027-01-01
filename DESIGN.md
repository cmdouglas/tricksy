# Tricksy — Design Document & MVP Development Plan

Tricksy is the server; **Texas 42** is the game it implements, and for now the only one. Where this
document says "the engine" it means `tricksy.games.texas42`. See §11.1 for what that split does and
does not buy.

## 1. Goals

Build a server-authoritative, asynchronous implementation of Texas 42 (partnership domino trick-taking, with nello, plunge, and sevens as special contracts) that multiple client types can share. The MVP ships a command-line client only; the architecture should make adding a web app, mobile app, or chatbot client later a matter of writing a thin client against an existing API, not rewriting game logic.

Design priorities, in order: correctness of rules, no leakage of hidden information (hands, remaining dominoes) to the wrong player, and support for play spread across minutes or hours. Real-time performance is not a concern.

## 2. Scope for MVP

In scope:
- 4-player, fixed-partnership games (2v2, partners seated across from each other)
- Bidding in points (30–42) or marks, and the special contracts nello, plunge and sevens
- Configurable rule variants selected at game creation: which special contracts are enabled (nello, plunge, sevens, splash, ...) and whether doubles count as their own suit
- Saved house-rule sets a player can name, edit, and apply to tables they create (section 5.1)
- Tables created either public or invite-only, with invites addressed by username (section 6.2)
- A browsable list of public tables with seats free
- Server-side move validation
- CLI client for creating/joining games, bidding, and playing
- Email notification when it's a player's turn
- Single region, single small DynamoDB table, no horizontal scaling concerns

Out of scope for MVP (noted for later):
- Web/mobile/chatbot clients
- Spectators
- Skill-based matchmaking: the open-table list above is a plain newest-first browse, not a matcher
- Ranking, stats, tournament play
- Bot players filling empty seats - designed in section 13, deliberately built last
- Real-time (websocket) updates - CLI will poll or rely on notification-triggered checks

## 3. High-Level Architecture

```
CLI  --->  API (API Gateway + Lambda)  --->  Domain/Rules Engine (pure library)
                    |
                    v
              DynamoDB (event log + materialized state)
                    |
                    v
        DynamoDB Streams -> Notification Lambda -> SES (email)
```

Key design decision: the rules engine is a pure, framework-free library (no AWS SDK calls inside it). It takes a state + a proposed move and returns either a new state or a validation error. The Lambda handlers are thin wrappers that load state, call the engine, persist the result, and return the player-specific view. This keeps the hard logic testable in isolation and reusable regardless of what infra sits around it.

Serverless (API Gateway + Lambda + DynamoDB) fits well here: traffic is bursty and tiny, state per game is small, and there's no always-on server to manage for a hobby-scale project.

## 4. Data Model

### 4.1 Storage approach: event log + materialized view

Each game is a DynamoDB partition. Rather than overwriting one JSON blob per move (which invites lost-update races and gives no history), store each action as an immutable, ordered event, and additionally cache the current derived state for fast reads.

Table: `Tricksy` (single-table design)

| PK | SK | Item type |
|---|---|---|
| `GAME#<gameId>` | `META` | Game metadata: `kind` (which game this is - section 11.1), seats (each with player id and username), `seat_count`, `status` of `WAITING`/`ACTIVE`/`COMPLETE`, `visibility` of `public`/`invite_only` and `review_visibility` of `public`/`private` (section 6.2), `allow_bots` (section 13.4), created_at, last_activity_at, the game's house rules (enabled contracts, per-contract options, doubles-as-own-suit flag, marks-to-win, default 7 - see section 5.1), and, once dealt, a `scores` map of `{label: int}`, denormalized so that a list of games can show it without reading `STATE` |
| `GAME#<gameId>` | `EVENT#<seq>` | One immutable event: bid, pass, trump declaration, domino play |
| `GAME#<gameId>` | `STATE` | Materialized current full state (server-side only — includes all hands), plus `version` for optimistic locking and `kind` (so a read that decodes state needs no second item). Does not exist until the game is `ACTIVE` |
| `PLAYER#<playerId>` | `GAME#<gameId>` | Lookup: which games a player is in, and their seat/turn/game status, plus the `version` that status reflects and the `notified_version` already emailed about, and last_activity_at, which puts the list in order (for "my games" queries and notification targeting - section 8) |
| `GAME#<gameId>` | `REQUEST#<requestId>` | Idempotency marker for a mutating request, storing the version it produced - a duplicate submission with the same client-generated request ID is a no-op returning the recorded version (section 9) |
| `PLAYER#<playerId>` | `PROFILE` | Username, contact channels, created_at (section 6.1), `is_bot` (section 13.4) |
| `USERNAME#<lowercased>` | `PLAYER` | Username uniqueness reservation, claimed by conditional put |
| `USERNAMES` | `<lowercased>` | One item per person, not bots, with their player id and username: everybody in one partition, in order, so that a search is one Query (section 6.2) |
| `TOKEN#<sha256(token)>` | `TOKEN` | Auth token: player id, device label, created_at, last_used_at, expires_at |
| `PLAYER#<playerId>` | `TOKEN#<sha256>` | Reverse lookup, so a player can list and revoke their devices |
| `VERIFY#<sha256(token)>` | `TOKEN` | A pending contact-channel verification: player id, address, expires_at (section 6.1) |
| `RESET#<sha256(token)>` | `TOKEN` | A pending password reset: player id, expires_at; short-lived and single use (section 6.1) |
| `PLAYER#<playerId>` | `RULESET#<ruleSetId>` | A saved house-rule set: display name, the encoded `HouseRules`, created_at, updated_at (section 5.1) |
| `GAME#<gameId>` | `INVITE#<playerId>` | An invite, from the game's side: read as a single `GetItem` when somebody tries to take a seat |
| `PLAYER#<playerId>` | `INVITE#<gameId>` | The same invite from the invitee's side, so "my pending invites" is one Query |

The `PLAYER#<playerId>` partition now carries five SK prefixes - `PROFILE`, `GAME#`, `TOKEN#`,
`INVITE#` and `RULESET#` - each list read being a `begins_with` query that cannot see the others.
The two invite items are one fact stored twice, once per access path, so they are written and
deleted together in a `TransactWriteItems` call: a half-invite would either be unusable or
invisible, and neither is a state worth being able to reach.

A game's id doubles as its join code (section 2): six characters from an alphabet omitting `I`,
`L`, `O`, `U`, `0` and `1`, so it survives being read aloud or typed from a phone screen. No
separate code-to-game lookup is needed, and a collision surfaces as the same conditional-put
failure that rejects a duplicate game id.

**Game lifecycle.** A game is created `WAITING`, and either `public` or `invite_only`, with only
its creator seated; players join seats until it is full. The join that fills the fourth seat deals
the first hand and flips `status` to `ACTIVE` in one transaction, conditioned on `status` still
being `WAITING` so two simultaneous fourth joins cannot deal twice. This lives entirely in the
storage layer: the rules engine has no notion of a partially seated game, and `new_game` still
takes four seats and deals.

**Open-games index.** Browsing public tables (section 6.2) is the one read that is not addressed by
a key the caller already holds, so it gets the table's only secondary index: `OpenGames`, on
`GSI1PK` (hash) and `GSI1SK` (range), projecting `ALL` - `META` is small, and projecting everything
means a browse row needs no follow-up read.

The index is **sparse**. A `META` item carries `GSI1PK = "OPEN#<kind>"` and `GSI1SK = <created_at>`
only while the game is public *and* `WAITING`; every other item in the table omits both attributes
and is therefore absent from the index entirely. An invite-only game never writes them. A public game
drops out when it is dealt, because `start_game` removes both attributes in the same conditional
update that flips `status` to `ACTIVE` - and that update is the only way a game can leave `WAITING`,
so there is no second place to remember. Browsing is then one query on `GSI1PK = "OPEN#texas42"`,
descending by `GSI1SK`, giving newest-first for free from an ISO-8601 timestamp's lexicographic
order.

The partition is namespaced by game kind rather than a bare `"OPEN"` so a browse can never mix games
(section 11.1). A GSI key format is settled by whatever is already indexed under it, which is why
this shape was chosen before anything was deployed rather than after.

Two consequences worth writing down. The single `"OPEN"` partition is a hot key, and a real limit at
some scale well past this project's; the escape is to shard it (`OPEN#<n>` for a small fixed `n`,
read scatter-gather), which needs no data migration, since the index is derived from `META` and
DynamoDB rebuilds it. And a GSI is **eventually consistent**: a table created a moment ago may not
appear in the next browse. That is acceptable - the creator has the join code and does not need the
list - but it does mean an integration test has to poll rather than assert immediately, and that
moto, being strongly consistent, will never reproduce the behaviour that makes the polling
necessary.

**Stream.** The table carries a `NEW_AND_OLD_IMAGES` stream, which is what section 8's notification
Lambda reads. The old image is the load-bearing half: every rule there is a *transition* -
`is_my_turn` becoming true, `status` becoming `COMPLETE` - and a new image alone cannot distinguish
one from a rewrite of the same value, which is the difference between one email and one per move.

Event example:
```json
{
  "PK": "GAME#7f3a",
  "SK": "EVENT#0012",
  "type": "PLAY_DOMINO",
  "actor": "playerId-3",
  "payload": { "domino": [4, 1] },
  "timestamp": "2026-08-09T14:02:11Z"
}
```

Current state is derived by replaying events from the last snapshot (or from scratch — a full hand is at most ~35 events, replay is cheap). The `STATE` item is a snapshot/cache for reads, rebuilt on every write inside the same transaction that appends the event, using a DynamoDB `TransactWriteItems` call conditioned on `version` to prevent concurrent-write races.

### 4.2 Player-specific view

The full `STATE` item is never returned to a client directly. A `project(state, playerId)` function in the domain layer strips other players' hands and the undealt boneyard, and adds derived fields useful to a client (whose turn it is, legal moves for the requesting player if it's their turn, current trick, score history). All clients — CLI now, web/app/bot later — consume this projected view, so hidden-information rules live in exactly one place. It includes the auction: every bid and pass, the bid currently winning (and later the one to make), and a plunge awaiting confirmation (section 13.1).

Once there is a contract that is won on points, `points_needed` says what each side must take to win the hand (30 and 13 for a bid of 30), and every finished trick carries its `points`. Clients add those up; how a trick or a bid is counted stays a rule of the engine. It is `None` for nello and sevens, which are won on tricks alone.

It also includes `last_hand`: the auction, contract, tricks and marks won of the hand before this one. The move that ends a hand deals the next in the same step, so otherwise nobody would see the last tile or the result. All of it was played face up. Tiles that were never played, because the hand ended early or nello's partner sat out, are not in it, and are not kept in the state either.

**A finished game hides nothing.** `review(state, events)`, beside `project()`, gives any signed-in player who has its code every hand, whether they played or not, as dealt and as played. It is the only thing that shows one player another's tiles, and it refuses any game that is not over. It is built from the event log, which it reads as a record and does not judge: replaying the moves through the engine would refuse a game played before a rule was corrected.

## 5. Domain / Rules Engine

Structured as a pure library, independent of AWS, with these components:

- **Domino & suit logic**: representation of the 28 tiles, suit-of-a-domino given trump (including doubles-as-trump variant), ranking within a suit/trump.
- **Bid state machine**: turn order for bidding, valid bid values (30–42 points, or marks), pass handling, re-bid rules, determining the winning bid and declarer.
- **Contract strategies**: a `Contract` interface with implementations for Standard, Nello, Plunge, Sevens, and Splash, each defining: who leads, whether/how a partner sits out or is dictated, trump-selection rules, legal-play rules, and scoring math for the hand. New contracts plug in without touching core trick logic — the engine holds a registry of known contracts keyed by name rather than a hardcoded switch.
- **When a hand ends**: at the end of the first trick after which its result cannot change, which is usually before the seventh. `Contract.score_hand` is asked after every trick and answers `None` while the tricks still to come could decide it: a points bid is over once it is made or out of reach, and a contract that must win or lose every trick is over at the first wrong one. Marks do not depend on by how much a bid is made or set, so playing on would change nothing.
- **Rule-variant flags**: every rule choice that varies between tables - which contracts are legal to bid, the terms each may be bid on, doubles-as-own-suit, marks-to-win - is per-game configuration rather than a global constant, set once at game creation (see `META` in section 4.1) and read by the bidding state machine and contract registry on every move. Section 5.1 defines the model.
- **Trick engine**: given current trick state and a proposed play, validates follow-suit legality and determines the trick winner.
- **Scoring**: count-domino values (5-5, 6-4 = 10; 5-0, 4-1, 3-2 = 5), trick points, comparison against the bid, mark accounting for game-to-N-marks.

This layer gets the heaviest test investment — property-based and table-driven unit tests covering suit-follow edge cases, each contract type, and scoring, since this is historically where domino-game implementations get subtly wrong.

### 5.1 House rules

A *house-rule set* is the complete set of rule choices a table plays under: which contracts are available, the terms each may be bid on, and how the game is scored. It is fixed when the game is created, stored on the `META` item, and threaded through every engine call as an argument - never read from module state. Two games created under different house rules must score and replay correctly side by side in the same process.

**Shape.** One frozen `HouseRules` value (`tricksy/games/texas42/house_rules.py`) carries:

| Field | Meaning |
|---|---|
| `enabled_contracts` | Which registered contracts may be bid this game. `standard` cannot be disabled. |
| `contract_options` | Per-contract terms: `Mapping[str, Mapping[str, OptionValue]]`, where `OptionValue = int \| bool \| str`. |
| `doubles_are_own_suit` | Whether doubles form a seventh suit rather than sitting in their number suit. |
| `allow_declared_lead` | Whether a leader may name which end of their tile is the suit led: `never` (default), `first_trick`, `always`. See section 5.2. |
| `marks_to_win` | Game length, default 7. |

`contract_options` is plain data, so the Phase 1 codec encodes it with no special cases and a replayed game gets byte-identical rules.

**Contracts declare their own options.** The core config type never names a specific contract - that would undo the registry. Instead the `Contract` protocol gains:

- `option_defaults() -> Mapping[str, OptionValue]` - the option keys this contract accepts, with the values used when the house does not override them.
- `option_limits() -> Mapping[str, OptionLimits]` - the least and most each option may be. Every option is a whole number.
- `validate_options(options, rules) -> None` - the contract's own checks on the merged result, for what limits cannot say.

A contract reads its effective terms through `HouseRules.options_for(name)`, which merges the game's overrides over that contract's defaults. Because `option_defaults()` enumerates the accepted keys, an unrecognised key is an error, which gives typo detection with no schema language.

Example: plunge and splash differ only in their entry bar and whether the partner must confirm, so those minimums are options rather than facts about the contract class:

```
HouseRules(
    enabled_contracts=frozenset({"standard", "nello", "plunge", "splash"}),
    contract_options={
        "plunge": {"minimum_doubles": 5, "minimum_marks": 4},  # a stricter-than-usual table
        "splash": {"minimum_doubles": 3, "minimum_marks": 2},  # the usual bar
    },
)
```

**Validation is two layers**, so `house_rules.py` stays dependency-free and importable without the registry:

1. `HouseRules.__post_init__` - structural checks that need no registry: `marks_to_win >= 1`, `standard` present in `enabled_contracts`, option values of the right type.
2. `contracts.validate_house_rules(rules)` - registry-aware checks, called from `new_game` so an invalid rule set can never produce a game: every named contract is registered, every contract given options is actually enabled, every option key is one that contract declares, every option is within its limits, and then each contract's own `validate_options` passes.

**What "makes sense" means.** A house-rule set is rejected unless it clears three tiers:

1. **Structural** - names resolve, the required contract is present, values are the right type and in range.
2. **Satisfiable** - every enabled contract must be biddable under the rest of the rule set. A doubles minimum above 7 can never be met (there are only 7 doubles); a mark minimum above the 7-mark bid ceiling can never be bid. Enabling a contract nobody can ever bid is a bug in the rule set, not a quirk of it.
3. **Coherent** - choices must not contradict each other across contracts. This tier is deliberately thin while entry bars are the only options, and it should stay thin: a rule set that is merely unusual is the table's business, and only a genuine self-contradiction is rejected. The one check today: plunge is by definition the heavier of the two doubles contracts, so if both are enabled, plunge's bar must be at least as hard as splash's on both axes. A game where splash demands more doubles or more marks than plunge has the two contracts inverted, and the names no longer mean what the rest of the design says they mean. This check lives inside the plunge and splash contracts, which receive the whole `HouseRules` in `validate_options`, so no core module learns their names.

   Note what is *not* checked. Plunge and splash score identically and plunge additionally needs the partner's confirmation, so at the default bars (plunge 4 doubles / 4 marks, splash 3 / 2) any hand that could plunge could instead splash, with no confirmation step and at the same reward. Plunge is therefore weakly dominated by splash whenever both are enabled. That is a property of the game, not an error in the rule set - most tables enable one or the other - so the validator records it in neither direction and lets the table play as it likes.

**Flag or new contract?** Both kinds of variant exist, and the line between them is *scope*, not size:

- A **game-wide** mechanic, applying uniformly to every contract the game enables, is a flag on `HouseRules`. `doubles_are_own_suit` is one: it changes suit membership, ranking and what may be trump, for every contract at once. Declared leads (section 5.2) is another.
- A **contract-specific** behavioural difference is a new registered contract, not a flag. This is exactly why `nello_low` is its own contract rather than a `nello` option (see section 12): only nello's own trick resolution changes, so the difference belongs behind the `Contract` protocol where the rest of the engine never sees it.

A contract may narrow a game-wide flag for itself through `contract_options` (a table might allow declared leads generally but not under nello), but never widen one past what the game allows. Narrowing is a table's business; widening is a contradiction, and the validator rejects it.

**Non-goal.** `HouseRules` selects among registered contracts, sets their numeric terms, and switches the game-wide mechanics enumerated above. It does not let a game invent a contract, and it is not an extension language: every option is a named field or a declared per-contract key that some engine module reads on purpose. Variants not yet modelled (the set penalty, the mark value of a made point bid, the bid floor and ceiling, the all-pass rule) are fixed for now; the point of the mechanism is that adding one later is adding an option, not another refactor.

**Saved rule sets.** A group that plays the same way every week should not retype its rules every
table, so a player may keep named `HouseRules` values on their account (`RULESET#` in section 4.1)
and name one when creating a game. This is a convenience layer on top of the model above and
changes nothing about it: a saved set is exactly a `HouseRules`, stored with the same encoder the
`META` item uses.

Three properties are load-bearing:

- **Applying a set copies it.** `META.config` already holds the game's own encoded rules, so a table
  created from a saved set is unaffected by later edits to that set - a game's rules cannot change
  under the players mid-game, and a replay of an old game reproduces the rules it was actually
  played under. This falls out of the storage model rather than needing enforcement, but it is a
  guarantee and should be tested as one.
- **A set is validated when saved**, through the same `contracts.validate_house_rules` that guards
  game creation. The reasoning matches the lobby's: an incoherent set that only failed at the table
  is a trap somebody saved weeks earlier and has since forgotten the shape of.
- **The id is opaque and the display name is not unique.** Same argument as `PlayerId` (section 12):
  keying on the name would make renaming a delete-and-recreate. A player keeps a handful of these,
  so duplicate names are a cosmetic matter for the client to warn about, not a correctness one worth
  a uniqueness-reservation item.

Sets are private to the player who owns them; they live under that player's partition, so a rule-set
id belonging to somebody else is simply not found, and access control needs no check of its own.

**Prebuilt sets.** Every player also has two that come with the server, under the ids `default` and
`tournament`. They are listed, read and named in `POST /games` like a saved set, so every client gets
them without doing anything, but changing or deleting one is a `403`. They live in the code
(`storage/rule_sets.py`), not the table. *Tournament* is "straight 42", as tournaments usually play it: trumps
only, to seven marks, a double the highest of its suit, no declared leads.

**What a form may offer** comes from `GET /house-rules`, which reads the contracts, their options and
the limits out of the registry. A client that wrote those down itself would miss a new contract.

### 5.2 Declared leads

A house rule some tables play: **the leader may name which of a tile's two ends is the suit led**, instead of the default rule that a non-trump lead calls for its higher end. Leading `3-2`, the leader may call it the three of twos rather than the two of threes, and everyone follows twos.

The option is three-valued rather than a boolean, because tables differ on how far the privilege extends:

| `allow_declared_lead` | Meaning |
|---|---|
| `"never"` (default) | The higher end names the suit, always. Current engine behaviour. |
| `"first_trick"` | The leader may declare on the first trick of each hand only. |
| `"always"` | The leader may declare on any trick they lead. |

Declaring is never compulsory under any setting: a lead with no declaration falls back to the higher-end rule.

**The model change this forces.** Today the led suit is *derived*, recomputed from the opening tile by `suits.led_suit()` wherever it is needed. Under this rule it becomes a *decision*, and a decision that cannot be reconstructed from the tiles alone. So the led suit becomes recorded state:

- `Trick` gains `declared_suit: Suit | None`, `None` meaning "apply the default rule".
- One helper, `suit_led(trick, trump, rules)`, returns the declaration if present and falls back to `led_suit()` otherwise. It replaces both existing `led_suit()` call sites, which sit together in `trick_rules.py` (follow-suit legality, and the trick winner). Every contract already routes through those two functions, so no contract changes.
- `PlayDomino` and `DominoPlayed` gain the declared suit. It **must** ride on the event: a log that recorded only the tile could not be replayed, since the suit led is no longer a function of the tile. This is the same argument that puts the plunge confirmation on the log.

Ranking needs no change at all. `rank_in_suit` already ranks a tile by its *other* end relative to whichever suit is asked about, so `3-2` is the two of threes or the three of twos depending only on the suit passed in.

**Trump does not become negotiable.** A tile with a trump end is a trump tile, and leading it leads trump. The declaration chooses between the two ends only when neither is trump, so a lead can never be laundered out of the trump suit. The alternative, letting the leader call `3-2` a two while threes are trump, would make trump membership a property of the trick rather than of the tile plus the hand's trump, and the rule that "a trump follows trump and nothing else" would stop having a well-defined meaning for the other three players.

**Doubles offer no choice**, under either setting of `doubles_are_own_suit`: a double belongs to a single number suit, or to the doubles suit alone. Nothing to declare.

**Scope across contracts.** The flag is game-wide and applies to every enabled contract, with two consequences worth stating. Under nello there is no trump, so every non-double a leader holds has two live ends and the privilege is at its strongest; a table that wants declared leads in standard play but not under nello narrows it there through `contract_options` (see section 5.1). Sevens has no suits, so there is nothing to declare and the leader is not offered it.

**Hidden information is unaffected.** The declaration is announced at the table, rides on the public `DominoPlayed` event, and appears in the current and completed tricks that `project()` already exposes. No new gate, and nothing for `project()` to filter.

## 6. API Surface (MVP)

REST-ish, a single FastAPI app behind one Lambda (via Mangum) and API Gateway:

- `POST /players` - register: username + password, returns the player id and a first token
- `POST /sessions` - sign in on a device, returns a bearer token
- `DELETE /sessions/current` - sign out, revoking this device's token
- `POST /web/players`, `POST /web/sessions` - the first two for a browser: the token goes in a cookie
- `GET /players/me` - own profile, contact channels, and active devices
- `POST /players/me/contacts` - add a contact channel, unverified
- `GET /players/me/contacts` - list my channels with their verified and notify flags
- `PATCH /players/me/contacts/{address}` - mute or unmute notifications to it
- `DELETE /players/me/contacts/{address}` - remove one
- `POST /players/me/contacts/{address}/verification` - send a verification token to it
- `POST /contacts/verify` - redeem a verification token; unauthenticated, the token is the credential
- `POST /password-resets` - request a reset link; always `202`, whether or not the username exists
- `POST /password-resets/confirm` - redeem a reset token, set a new password, revoke every device
- `POST /players/me/rule-sets` - save a named house-rule set, for the game that `kind` names (default `texas42`)
- `GET /players/me/rule-sets` - list the prebuilt sets, then my saved ones, for every game; each says its `kind`
- `GET /players/me/rule-sets/{ruleSetId}` - read one
- `PUT /players/me/rule-sets/{ruleSetId}` - replace its name and rules, but never its `kind`
- `DELETE /players/me/rule-sets/{ruleSetId}` - delete it
- `GET /house-rules?kind=` - what a rule set for this game may say, and the limits of each number
- `POST /games` - create game, returns the game code; creator takes a seat. Takes the game's `kind` (default `texas42`), either an inline house-rule body or a saved `ruleSetId`, a `visibility` of `public` (default) or `invite_only`, a `review_visibility` of `public` or `private`, `allow_bots` (default true), and up to ten usernames to invite
- `POST /games/{id}/join` - join with a seat
- `POST /games/{id}/bots` - put a bot in a seat; any seated player may (section 13.4)
- `GET /games/{id}` - get my current player-projected view
- `GET /games/{id}/review` - every hand of a finished game, everybody's tiles included; for any player, or only its own if the table is private, and 409 until it is over (sections 4.2, 6.2)
- `GET /games/open?kind=` - browse one game's public tables with seats free, newest first
- `GET /players?search=` - up to eight people whose username starts with this, to invite (section 6.2)
- `POST /games/{id}/invites` - invite a player by username; any seated player may
- `GET /games/{id}/invites` - who is currently invited to this table; seated players only
- `DELETE /games/{id}/invites/{playerId}` - revoke an invite (a seated player) or decline one (the invitee)
- `GET /players/me/invites` - my pending invites
- `GET /players/me/games` - list games I'm in, with whose-turn-is-it flags. With `watching=<id>&version=<n>`, also that game as `changed`, if it is newer than version `n`: the one request that an open page repeats
- `GET /players/me/games/active` and `/finished` - the same games a page at a time (`page`, `size`), newest first, each with its players and score. Active is everything unfinished: my turn first, tables still filling last. Every page reads all of the player's small `PLAYER#` items to order them, but `META` only for the games shown
- `POST /games/{id}/moves` - submit any move, discriminated on `kind`

All mutating endpoints: validate via the domain engine, append event + update materialized state transactionally, return the caller's new projected view. Idempotency: each mutating request carries a client-generated request ID in an `Idempotency-Key` header; duplicate submissions with the same ID are no-ops returning the prior result.

**There is one move endpoint, not one per phase.** Its body is discriminated on `kind` over the engine's whole move alphabet - `BID`, `PASS`, `CONFIRM_BID`, `DECLARE_CONTRACT`, `PLAY_DOMINO` - so bidding, the plunge confirmation, declaring trump and playing a tile all post to the same place. Nothing is lost by merging them: the handler never inspects the move, so a per-phase URL said nothing the body did not already say. What is gained is that these are the same `kind` tags `project()` stamps on each entry of `legal_moves`, so **a client can post a legal move straight back** rather than keeping a table that maps move kinds to paths.

The client never sends a version. The server reads the current one, applies the move and writes conditionally in the same request, so optimistic-concurrency bookkeeping stays server-side. A seated caller's `GameResponse` does report the `version` its view was projected from, but it is read-only: no request accepts one. It exists so a client can build an `Idempotency-Key` that names the turn it is answering, which is how two runs of the same bot are kept from moving twice (section 13.4). A lost race surfaces as `409`, with no automatic retry — real contention is impossible in a turn-based game, since a concurrent submission by another player is rejected as out-of-turn first and a resubmission by the same player is absorbed by its idempotency key.

### 6.1 Authentication

**Bearer tokens, one per device, revocable individually.** A request proves identity with
`Authorization: Bearer <token>`; the token resolves to a player id through a single `GetItem` on
its hash. This is the durable half of the decision, and it is independent of how tokens are
minted: adding a magic link or an OIDC flow later means adding a way to mint a token, not changing
the handlers, the game storage, or any client's request path.

Tokens do not expire and are revoked explicitly, matching how a CLI credential file behaves in
practice and suiting play spread over days. A player accumulates one token per device, so signing
in on a phone leaves a desktop session alone and losing a device revokes exactly one credential.

Minting for MVP is **username + password**, hashed with `hashlib.scrypt` from the standard
library. Passwords get a deliberately slow hash; tokens, being high-entropy random values, get
sha256, which is the appropriate choice for each. Nothing here needs a dependency or an external
service, so the whole auth path is testable offline.

**A browser keeps its token in a cookie.** `POST /web/players` and `POST /web/sessions` do what their
namesakes do but put the token in an `HttpOnly`, `SameSite=Strict` cookie and leave it out of the
response, so no script on the page can read it and no other site can use it. It is the same kind of
token, revoked in the same way, and an `Authorization` header is used before it. The cookie is `Secure`
unless `TRICKSY_WEB_URL` says that the site is on plain `http`, as it is on a developer's machine.

**Contact channels are managed after signup, and verified before use.** A channel starts
unverified; `POST /players/me/contacts/{address}/verification` mails a single-use token, and
`POST /contacts/verify` redeems it. That last endpoint is deliberately unauthenticated - the token
*is* the credential, and it arrives in an email the player may open on a device that has never
signed in. A channel also carries a `notify` flag, so notifications can be muted without deleting
the address. Verification is not bookkeeping: it is the gate deciding who the server is willing to
send to, both for turn notifications (section 8) and for password reset below. If the mail service will
not send to the address, which in SES's sandbox is any address not verified in AWS, the answer is
`409 EMAIL_REFUSED`: the channel stays, unverified, and can be tried again.

**Password reset** is `POST /password-resets` (a username) followed by
`POST /password-resets/confirm` (the token and a new password). Three properties, each ruling out
an easier and wronger version: the request returns `202` whether or not the username exists, for
the same reason sign-in will not say which half of a credential was wrong, and even if the mail then
cannot be sent, which is only logged; the mail goes only to a
**verified** channel, since an unverified address may be one an attacker supplied; and a completed
reset revokes every issued token, because "somebody took my account" and "reset my password" are
in practice the same event, and leaving the intruder's device signed in defeats the point.

**Login rate limiting** remains deferred to the hardening phase (Phase 7); until then the floor is
scrypt's cost plus error messages that do not distinguish an unknown username from a wrong
password.

The threat model justifies that floor. An attacker who impersonates a player can see a hand and
play moves — grief, not fraud. There is no money and no meaningful personal data beyond a display
name and whatever contact channel a player volunteers. Hidden-information leakage is still design
priority #2, so this is not nothing, but every option considered clears that bar comfortably; the
differences between them are about recovery and friction rather than strength.

### 6.2 Table visibility and invites

Until now the join code has been the whole of a table's access control: holding it is permission to
sit down, and a table nobody told you about is unreachable. That collapses two separate wishes - "I
want to play with these three people" and "I want a game, whoever shows up" - into one mechanism
that serves neither well. So a table declares which it is at creation:

| `visibility` | Who may take a seat | Listed in `GET /games/open` |
|---|---|---|
| `public` (default) | Anyone with the code | Yes, while `WAITING` with a seat free |
| `invite_only` | Only an invited player | Never |

`public` is the default because it is exactly today's behaviour, so nothing that exists changes
meaning.

**An invite is a permission grant, not a seat reservation.** It records that a player may join, and
they still pick whichever seat is open when they arrive. The alternative - an invite naming and
holding a seat - was rejected because it adds a second reason a seat can be unavailable, and seat
claiming is the one place in the lobby where concurrency actually bites (section 4.1): keeping it a
single conditional update with exactly one way to fail is worth more than letting a host arrange
partnerships in advance. A host who cares about seating can say so out of band.

**Any seated player may invite.** There is no host role, and the seats map has no creator field to
add one to. A casual game fills up by everybody at the table pulling in whoever they know, which is
also what makes the missing-creator concept a feature rather than an omission.

**The check belongs in the storage layer's seat claim**, next to the existing seat-taken,
already-seated and not-joinable checks, rather than in a handler. Storage is the single authority on
who may sit down; a second gate above it is a second thing to keep in agreement with the first.

The check is a read-then-write, deliberately. Its one window is an invite revoked in the seconds
between the read and the claim, which lets one join through that should have been refused. Closing
it means promoting the claim to a transaction with a `ConditionCheck` on the invite item, which
costs the precise `ConditionalCheckFailedException` attribution the claim currently uses to tell the
caller *which way* they lost - seat taken, or game already dealt. Against the threat model in
section 6.1 that is a bad trade: the failure is one unwanted player at a casual game, and the
remedy is to not invite them again.

A consumed invite is deleted when the join succeeds, so it stops appearing in the invitee's pending
list. An invite to a game that fills up without them is left in place and filtered on read, since
the alternative is a fan-out delete inside the deal transaction to save a row nobody is looking at.

**A table's invites are readable by the players at it.** `GET /games/{id}/invites` is the host-side
counterpart to `GET /players/me/invites`, gated on the caller being seated - the same gate the
invite-sending endpoint uses, and for the same reason: who has been asked to a table is table
information, and every seat may invite. It exists because revoking is addressed by player id and
nothing else hands one out: `POST /games/{id}/invites` returns the id once, in a response a client
has no reason to keep, so without this read an invite can be sent but not practically taken back.
The `GAME#/INVITE#<playerId>` item already carries the invitee's username alongside their id, so
this is one query and no new item shape.

**Reading a table you are not seated at.** An invitee needs to see the house rules and who is
already there before deciding, so `GET /games/{id}` widens from strictly-seated to three cases:

| Caller | Response |
|---|---|
| Seated | Unchanged: lobby fields plus their projected `view` |
| Invited, or the table is public and `WAITING` | Lobby fields only, `view: null` |
| Anyone else | `403` |

The rule this establishes is that **the view is projected only for a seated caller**, replacing the
current test of whether the game has been dealt. A non-seated caller never reaches `project()` at
all, which keeps section 4.2's single gate exactly as narrow as it was while widening what the lobby
around it will show.

**Who may review the finished game** is a second choice, `review_visibility`, because who may sit down
and who may look back are different wishes. A `public` review is open to any player with the code; a
`private` one only to the four who played, and anybody else gets `403 REVIEW_PRIVATE`. A table that does
not say is private if it is invite-only and public otherwise, and so is every table from before there was
a choice. It is fixed at creation, there being no host to change it, and the table shows it before
anybody sits down. It hides the review alone: it is no part of the rules, so the engine never hears of it.

**Finding somebody to invite.** `GET /players?search=` matches the start of a username, from two letters,
and answers with at most eight. It tells any signed-in player who has an account, which inviting by exact
name already did one guess at a time; it never shows an address. Everybody's name is in one partition,
which is one Query to search and costs one more item at registration. A single partition takes around a
thousand writes a second, far beyond how fast people will register. Bots are left out, being seated
rather than invited. People who registered before this are added by `python -m tricksy.storage.accounts`.

## 7. CLI Client (MVP)

A thin client with no game logic of its own - it renders the projected view and posts moves.

Domino notation: `a-b` (e.g., `6-4`, `5-5`). Card notation: rank then suit (`QS`, `TH`), or `BJ` and `LJ` for the jokers. Status output renders hand, trump, current trick, and score in plain text/ASCII.

**The CLI is a client of the API, not a component of the server.** It imports nothing from
`tricksy.games` and nothing from `tricksy.storage`, and it carries its own tables of seat and suit names
rather than importing the enums. That costs a duplicated name table; what it buys is that section
11's claim - a new client needs the API and the projected view and nothing else - becomes a fact
provable by an import check rather than an assertion. A CLI that reached for `Suit` to print
"fives" would be a client that a web or chatbot front end could not be written the same way as, and
the duplication risk is bounded because a double-six set does not grow an eighth suit.

The same rule from the other direction: the CLI never derives anything the server already says. It
does not compute whose turn it is, whether a bid is legal, or which tiles may follow - it prints
`to_act` and formats `legal_moves`. The most it does with rules knowledge is render each legal move
as the command that would submit it, which is formatting, not deciding.

It is built on stdlib `argparse`, and needs one runtime dependency of its own (an HTTP client),
carried in a `cli` optional extra so the Lambda bundle does not ship it.

Every endpoint in section 6 is reachable from a command:

| Command | Endpoint |
|---|---|
| `tricksy register <username>` | `POST /players` |
| `tricksy login <username>` | `POST /sessions` |
| `tricksy logout` | `DELETE /sessions/current` |
| `tricksy whoami` | `GET /players/me` |
| `tricksy contacts` | `GET /players/me/contacts` |
| `tricksy contact add <address> [--kind email]` | `POST /players/me/contacts` |
| `tricksy contact remove <address>` | `DELETE /players/me/contacts/{address}` |
| `tricksy contact verify <address>` | `POST /players/me/contacts/{address}/verification` |
| `tricksy contact confirm <token>` | `POST /contacts/verify` |
| `tricksy contact mute\|unmute <address>` | `PATCH /players/me/contacts/{address}` |
| `tricksy forgot-password <username>` | `POST /password-resets` |
| `tricksy reset-password <token>` | `POST /password-resets/confirm` |
| `tricksy rules save <name> [--game spades] [rule flags]` | `POST /players/me/rule-sets` |
| `tricksy rules list` | `GET /players/me/rule-sets` |
| `tricksy rules show <id>` | `GET /players/me/rule-sets/{ruleSetId}` |
| `tricksy rules replace <id> <name> [rule flags]` | `PUT /players/me/rule-sets/{ruleSetId}` |
| `tricksy rules delete <id>` | `DELETE /players/me/rule-sets/{ruleSetId}` |
| `tricksy create-game [--game spades] [rule flags] [--visibility] [--review-visibility] [--no-bots] [--rule-set <id>]` | `POST /games` |
| `tricksy join <code> --seat <seat>` | `POST /games/{id}/join` |
| `tricksy add-bot <code> --seat <seat>` | `POST /games/{id}/bots` |
| `tricksy open [--game spades]` | `GET /games/open` |
| `tricksy status <code>` | `GET /games/{id}` |
| `tricksy games` | `GET /players/me/games` |
| `tricksy invite <code> <username>` | `POST /games/{id}/invites` |
| `tricksy invited <code>` | `GET /games/{id}/invites` |
| `tricksy uninvite <code> <username>` | `GET` then `DELETE /games/{id}/invites/{playerId}` |
| `tricksy decline <code>` | `DELETE /games/{id}/invites/{own id}` |
| `tricksy invites` | `GET /players/me/invites` |
| `tricksy bid <code> 32 \| pass \| 2-marks \| 4-marks --contract plunge \| confirm \| decline`, or in spades `4 \| nil` | `GET /games/{id}`, then `POST /games/{id}/moves` |
| `tricksy declare <code> trump=fives \| trump=doubles \| nello` | `GET /games/{id}`, then `POST /games/{id}/moves` |
| `tricksy play <code> 4-1 [--declare treys]`, or in spades `QS` | `GET /games/{id}`, then `POST /games/{id}/moves` |

The five spellings of `bid` are one command because they are three request bodies on one endpoint,
discriminated on `kind` - the plunge confirmation being an auction move rather than a phase of its
own (section 6). `uninvite` makes two calls because revocation is
addressed by player id and people are not (section 6.2). The commands that move read the table first, because what
`4` means depends on the game; so does `rules replace`, because which flags fit depends on the set.

`contact verify` and `contact confirm` are two commands rather than one for the same reason they
are two endpoints: the token arrives by email, minutes or hours later, possibly on another
machine. Both work signed out - like `register` and `login`, but for a different reason: the token
they carry is itself the credential (section 6.1).

House-rule flags on `create-game` and `rules save` follow section 5.1's model directly:
`--contracts nello,plunge,sevens`, `--marks 7`, `--doubles-trump`, `--declared-leads first_trick`,
and `--set plunge.minimum_doubles=5` for per-contract options. For spades they are `--points`,
`--no-nil`, `--bags`, `--bag-penalty`, `--losing-score` and `--deck`. A flag of the other game is a usage error.
`--rule-set <id>` is exclusive with all of them. `--seat` takes `0-3` or `north|east|south|west`; the wire value stays the integer.

### 7.1 Credentials and profiles

A signed-in device holds its bearer token in `~/.config/tricksy/config.json` (honouring
`XDG_CONFIG_HOME`), written `0600`, alongside the API base URL. A file rather than an environment
variable, because a token minted by `tricksy login` has to outlive the shell that ran it - the same
reasoning that makes tokens non-expiring in section 6.1.

The file holds a map of named **profiles**, each one player: `--profile` or `TRICKSY_PROFILE` selects
one. This is not a convenience. A four-handed game needs four accounts, and the MVP's own
dogfooding milestone is one person driving all four from one machine; without profiles that means
four separate home directories. It also happens to be what a Phase 6 bot needs to run beside its
owner's session.

Signing out revokes the token server-side and drops the profile locally, so the two cannot disagree.

### 7.2 Output and exit codes

Human-readable text by default; `--json` prints the response body verbatim instead. The JSON mode
exists so scripts and the eventual bot (section 13) consume data rather than parse ASCII, and so
tests can assert on values rather than on formatting.

Failures are reported from the `code` in the API's error envelope, never from the status alone or
from the message prose - section 6's error responses carry a stable machine-readable symbol for
exactly this. The code maps to an exit status:

| Exit | Meaning | Codes |
|---|---|---|
| 0 | success | |
| 1 | unexpected: a network failure, or a code this client does not know | |
| 2 | usage error, argparse's own convention | |
| 3 | who are you | `NOT_AUTHENTICATED`, `INVALID_TOKEN`, `INVALID_CREDENTIALS` |
| 4 | the rules say no | `ILLEGAL_MOVE`, `RULES_ERROR`, `UNKNOWN_CONTRACT`, `INVALID_REQUEST` |
| 5 | the world moved | `OUT_OF_TURN`, `VERSION_CONFLICT`, `SEAT_TAKEN`, `ALREADY_SEATED`, `GAME_NOT_JOINABLE`, `GAME_NOT_STARTED`, `GAME_ALREADY_EXISTS`, `USERNAME_TAKEN`, `NO_BOT_AVAILABLE` |
| 6 | no such thing | `GAME_NOT_FOUND`, `RULE_SET_NOT_FOUND`, `PLAYER_NOT_FOUND` |
| 7 | not allowed | `NOT_A_PLAYER`, `NOT_INVITED`, `BOTS_NOT_ALLOWED` |

An unrecognised code exits 1 rather than crashing, so the server may add one without breaking a
client that has not been updated.

Each move command sends a fresh `Idempotency-Key`. It deliberately does not persist one to reuse on
a retry: in a turn-based game the move that follows yours is somebody else's, so a resubmission the
CLI makes after a lost response is rejected as `OUT_OF_TURN` before it could ever apply twice. That
is the same argument section 6 makes for not retrying a `409`, and a pending-request file would be
machinery guarding a case the turn order already rules out.

### 7.3 What the CLI points at

`--api-url`, or `TRICKSY_API_URL`, defaulting to `http://127.0.0.1:8000`. For the MVP that is a local
`uvicorn` over DynamoDB Local, which is what the dogfooded game is played against; deploy scripting
stays in Phase 5 (section 10). The base URL is the whole of the CLI's coupling to where the server
lives, so a provisioned endpoint later is a configuration change and not a code change.

## 8. Notifications (MVP)

A game measured in hours only works if a player who is not watching a terminal is told when
something needs them. DynamoDB Streams on the `Tricksy` table triggers a notification Lambda, which
sends an email via SES ("It's your turn in game 7F3AKM"). No push infrastructure is needed for a
CLI-only MVP, and this is the extension point for SMS, push or a chat bot later - a new
implementation of the sender protocol, not a new trigger, because the interesting work is deciding
*who* to tell and that does not vary by client type.

**Email is the fallback, not the first word.** The web client (section 11.2) shows a turn within
seconds, so a turn is mailed only once it has waited ten minutes.

**The trigger is the `PLAYER#` item, not the event log.** Every write already stamps `is_my_turn`
and `status` onto each of the four `PLAYER#<playerId>/GAME#<gameId>` items in the same transaction
as the move (section 4.1). So whose turn it is has already been computed, by the one component
entitled to compute it, and the stream record naming the player *is* the notification. Two
transitions on items in the recipient's own `PLAYER#` partition cover everything worth an email:

| Transition | Message |
|---|---|
| `is_my_turn` true at a new `version` on `GAME#<gameId>` | It's your turn, after ten minutes |
| Insert of `INVITE#<gameId>` | You've been invited to a table, at once |

**How the waiting works.** The notifier puts `{game_id, player_id, version}` on an SQS queue with a
ten-minute delivery delay. When it comes out, a second Lambda reads that `PLAYER#` item and sends only
if it is still that player's turn *at that version*. The version matters: if they have moved and their
turn has come round again, they are playing, and the later turn has its own message. It also covers
winning a trick and then not leading the next, where `is_my_turn` never changes. Locally the pump holds
the queue in memory; restarting it rebuilds the queue from the stream and starts the wait again.

The consequence worth stating: **neither Lambda reads the `STATE` item**, so they never see a hand,
and section 4.2's gate is not something they can bypass because they hold nothing to leak. The rejected
alternative was streaming on `EVENT#` items and recomputing the current player, which would have to
reach for `STATE` or replay the log to answer a question already answered, and would put a second
whose-turn-is-it implementation next to the first.

Two supporting details. Streams and SQS are both **at-least-once**, so an email that has gone out is
marked on the item it was about (`notified_version` for a turn, `notified` for an invitation) and a
redelivery finds the mark. It is written after the send, so a failed send is retried. And a message
goes only to a contact channel that is `verified` and not muted (section 6.1), which is what makes
email verification part of this phase rather than a later nicety: it is the gate on who the server is
willing to write to.

Emails link to the site when `TRICKSY_WEB_URL` says where it is, beside the CLI command. It is never
worked out from the request, whose sender could then have a reset token mailed inside a link to their own
site. A token follows a `#` in its link, which keeps it out of access logs.

There was a game-over email until ROADMAP.md 8.1. The end of a game asks nothing of anybody, and
whoever wants to know will look.

## 9. Non-Functional Notes

- **Optimistic concurrency**: `version` field on `STATE`, conditional writes reject stale mutations (relevant mainly for double-submission, not real contention, given turn order).
- **Idempotency**: client request IDs as above.
- **Abandoned games**: out of scope for MVP logic-wise, but log last-activity timestamp per game now so a timeout/forfeit feature can be added without a data migration later.
- **Testing**: unit tests on the domain engine (highest priority), integration tests on the Lambda handlers against a local DynamoDB, and a scripted end-to-end 4-player CLI game as a smoke test.

## 10. Development Plan

**Phase 0 — Domain engine (no infra)**
Build the pure rules library: dominoes, suits/trump, bidding state machine, the four contract strategies, trick resolution, scoring. Full unit test suite. This phase produces a library that could, in principle, run a whole game in-memory with no network involved — useful as a milestone demo.

**Phase 1 — Persistence**
Design and implement the DynamoDB event log + materialized state + `project()` view function. Write the replay-from-events logic and snapshotting. Test against local DynamoDB (dynamodb-local or similar).

**Phase 2 — API layer**
Lambda handlers wrapping the domain engine and persistence layer, behind API Gateway. Contract tests for each endpoint (valid move, invalid move, out-of-turn, stale version). Authentication is resolved in section 6.1 as per-device bearer tokens the app itself checks, so there are no API Gateway API keys to wire up.

**Phase 2.7 - Tables**
Saved rule sets, invite-by-username, public/invite-only visibility, and the open-games browse (sections 5.1, 6.2). Before the CLI on purpose: these are all table-setup surface, and the CLI's command set should be written once against the finished shape rather than grown into it.

**Phase 3 - CLI client**
Implement the command set in section 7 against a locally hosted API - `uvicorn` over DynamoDB Local - including the Phase 2.7 commands. Dogfood a full 4-player game manually: four profiles (section 7.1) in four terminal sessions. Nothing is provisioned in this phase; deploy scripting stays in Phase 5, and the CLI reaches a real endpoint later by changing `--api-url` and nothing else.

**Phase 4 — Notifications**
DynamoDB Streams → Lambda → SES, for the three transitions in section 8: your turn, you've been invited, your game is over. Carries the account work section 6.1 deferred until a send channel existed - contact-channel management, email verification and password reset - since verification is what decides who may be mailed at all. Verified against real play across a delay (the "hours between moves" case), locally: DynamoDB Local implements the Streams API, so nothing is provisioned in this phase either and deploy scripting stays in Phase 5.

**Phase 5 - Deployment**
Section 14. The table, the API and the notifier provisioned from code with AWS CDK in Python: one stack, one region, one environment, deployed by hand. The milestone is a full 4-player game against the deployed endpoint with `--api-url` as the only client-side change, and real turn emails arriving in between.

**Phase 6 - Bot players**
Section 13. Monte Carlo sampling over the projected view, aiming for a competent casual player. Starts by adding the auction to that view, which human players are missing too. After everything above on purpose, since a bot is a client of the finished API.

**Phase 8 - Web client**
Section 11.2. Taken ahead of Phase 7.

**Phase 9 - Spades**
Section 15. A second game, across the engine, storage, API, CLI, website and bots.

**Phase 7 - Hardening**
Abandoned-game handling, better CLI error messages/help, login rate limiting, deeper observability, and a CI deploy for the stack Phase 5 leaves on a manual `cdk deploy`. Interchangeable in order with Phase 6.

Suggested order of effort: Phase 0 is the highest-risk, most logic-dense piece and should be done and well-tested before any AWS resources are provisioned — bugs there are cheapest to fix in isolation.

## 11. Notes for Future Clients

Because the domain engine and the player-projected view are both client-agnostic, adding a new client should mean:

- **Web app**: new frontend calling the same REST API; swap API-key auth for a session-based auth if desired; render the same projected-view JSON instead of CLI text.
- **Mobile app**: same API; add push notifications (APNs/FCM) as an alternative branch in the Phase 4 notification Lambda, keyed off a device token registered per player, no change to game logic.
- **Chatbot (Slack/Discord)**: same API; the bot posts the projected view as a formatted message and maps chat commands (`/tricksy bid 32`) to the same endpoints. Turn notifications become bot DMs instead of email — again, just a new branch in the notification Lambda.

None of these require touching the domain engine, persistence layer, or API contract, provided the projected-view shape stays generic (plain data, not CLI-formatted text) from day one. Worth double-checking in Phase 1 that `project()` returns structured JSON rather than anything CLI-specific.

The Phase 3 CLI is the first test of this claim rather than a restatement of it, because it imports nothing from `tricksy.games.texas42` or `tricksy.storage` (section 7). That is checkable, and checked: if the CLI can be written against the API alone, so can a client that is not written in Python at all.

### 11.1 Notes for a second game

The extensibility axis above is *clients*. A different game (Spades, Hearts, another domino game) is a different axis. **Supporting one was not a goal when this section was written. It now is: section 15 says how, and since ROADMAP.md 9.2 the server has a registry of games.** The rest of this section says how it was prepared for, and where it says there is no registry it describes the code before that. Section 5.1's non-goal is unaffected: `HouseRules` selects among registered contracts and is not an extension language. There is no `Game` protocol, no game registry, and nothing dispatches on which game is being played.

What was done instead, while nothing was yet deployed, is a small set of hedges chosen on one rule:

> **Hedge what goes on disk or on the wire. Do not hedge code shape.**

A discriminator missing from a persisted item is a backfill over an immutable event log (invariant 6), and a URL is settled the moment a client depends on it. A missing abstraction in `codec.py` is a refactor - no more expensive in two years than today, and cheaper then, because the second game's actual shape would be known rather than guessed. So the disk and wire were hedged and the code was not:

- **`kind` is written on every item that needs to be self-describing**: `GAME#/META`, `GAME#/STATE`, `PLAYER#/GAME#` and `PLAYER#/RULESET#`, from `tricksy.games.texas42.GAME_KIND` (`"texas42"`). It is read back with a default, so an item written before it existed still decodes. `EVENT#` items deliberately carry none: they are partition-scoped under a `GAME#` whose `META` already says the kind, and the log is never replayed without the `config` and `players` that come from that same item. A saved rule set's `kind` must match the table it is applied to - checked in the game-creation handler, the only place the two meet.
- **The `OpenGames` GSI partition is `OPEN#<kind>`**, not a bare `OPEN`. A GSI key format is settled by the data already indexed under it.
- **The lobby no longer derives its table size from the engine.** `seat_count` is stored on `META`, seats are plain `int` throughout `tricksy.storage.lobby`, and "is this table full" is a count against the stored number rather than `len(Seat)`. The one place the engine's own `Seat` type re-enters is `_deal`, which is the call into the engine. This was the only hard four-handed assumption outside the engine.
- **`META.scores` is an open `{label: int}` map**, not a fixed pair of partnership keys. For 42 the labels are `north_south`/`east_west`, and nothing that reads it knows that. This is what makes `tricksy.notifications` free of any one game's scoring shape - it already imported nothing from `tricksy.games.texas42`, and now nothing in it encodes how 42 scores either.
- **All moves go to one endpoint, `POST /games/{id}/moves`**, discriminated on `kind`, replacing `/bid`, `/contract` and `/play`. This is a simplification on its own terms: `_submit` never inspects the move, so the three URLs carried nothing the body did not, and the `kind` tags are exactly the ones `project()` puts on each `legal_moves` entry - so a client can post back what the server just offered it, with no table mapping kinds to paths. A game with a different move vocabulary is a different union behind the same route.

Deliberately **not** done, all of it pure code with nothing persisted or exposed at stake: a `Game` protocol or game registry; a per-kind codec registry over `codec.py`/`events.py`/`replay.py`; a generic move/event envelope in the engine; per-kind dispatch in `tricksy.cli.render`.

**The engine's package path is the one exception, and it is a rename rather than an exception to the rule.** The rules engine was `t42.engine` when the project itself was called `t42`; it is now `tricksy.games.texas42` under the project name `tricksy`. Moving it was free at the moment the whole package was being renamed anyway, and doing it then cost one churn of ~300 import lines instead of two. Nothing about the move is an abstraction: there is still no `Game` protocol, no registry, and no dispatch, and `tricksy.storage` still imports one concrete engine by name. What changed is that the project no longer shares a name with the single game it implements, so `tricksy.storage`, `tricksy.api` and `tricksy.notifications` no longer read as 42-specific when none of them are. `GAME_KIND` stayed `"texas42"`, since that value names the game and is already written to disk and returned on the wire.

The one thing the new directory does buy is a sharper layering check: `tests/cli/test_layering.py` and `tests/notifications/test_layering.py` now forbid the whole `tricksy.games` package rather than one engine by name, so a second engine is covered the day it is added rather than the day someone remembers those files.

For the second game, the extraction boundary is already small: `new_game` / `apply_move` / `legal_moves` / `project`, a codec quintuple, and `events_for_move` - the public surface of `tricksy.games.texas42`, which is what a sibling package under `tricksy.games` would have to supply. Everything `tricksy.storage` does with a `GameState` beyond encode and decode is three accessors - `.phase` for `GAME_OVER`, `.players` plus `.to_act` for the `is_my_turn` denormalization, and `.marks` for the score denormalization.

One thing a second engine would have to honour, worth knowing because it is invisible from the outside: `tricksy.storage.replay` deals by substituting a recorded deal for `Random.shuffle`, so it depends on the engine dealing with **exactly one `rng.shuffle(deck)` per hand**, sliced in seat order. An engine that deals differently would make replay drift silently rather than fail. Both docstrings say so.

### 11.2 The web client

ROADMAP.md Phase 8. Somebody can register, sign in, start a table and play a whole game against bots
or people, on a phone or a desktop. Its decisions:

- **It decides nothing.** It offers exactly the `legal_moves` in the view and posts the chosen one back
  unchanged, as the CLI does.
- **One origin.** The site calls `/api/...`, which is proxied to the API: by CloudFront on AWS, nginx in
  Compose and Vite in development. No CORS policy is needed.
- **Sign-in is an `HttpOnly`, `SameSite=Strict` cookie** holding the same bearer token a CLI has. Page
  scripts cannot read it, and it never appears in a response body.
- **It polls**, every couple of seconds while a game is open. One request asks for the list of games and for
  the open game if it has changed, so a quiet game is not read at all. WebSockets would need a second API and a
  table of connections to save a second or two in a game played over hours.
- **Moves are shown one at a time.** Three bots can move between two polls, so the page works out what
  happened between two views and plays it back. That needs the finished hand to be in the view, since a
  new one is dealt in the same step that ends the last.
- **A contract, the end of a hand and the end of the game are announced** across the screen for a moment.
  They are worked out from the same steps, which wait for them, except for whoever is to act: nothing on the
  page is ever held back from them.
- **On your turn** the tab's title alternates and, if switched on, a sound plays. No push notifications:
  email covers a closed page.

## 12. Open Questions

- Resolved: doubles-as-own-suit and which special contracts are enabled are per-game configuration, set at creation (see sections 4.1, 5.1). Six contracts ship in Phase 0: standard, nello, nello_low, sevens, plunge, splash.
- Resolved: contract rule variants. The doubles and marks minimums below are the **defaults** a table gets when it says nothing; each is a per-contract house-rule option a game may override at creation (section 5.1). Everything else below is intrinsic to the contract and not configurable.
  - **Nello / nello_low**: two separate registered contracts rather than one contract with a doubles-handling flag, since regional practice differs. `nello` (default, enabled by default): doubles form their own suit, ranked 6-6 high down to 0-0 low — fixed to this contract regardless of the game's `doubles_are_own_suit` flag. `nello_low`: doubles rank lowest in their number suit; off by default, enabled per game like splash. Both: declarer's partner sits out (hand is played 3-handed), declarer leads first, no trump, declarer's side must lose every trick or the bid is set.
  - **Plunge**: bidder holds 4+ of the 7 doubles, bids 4+ marks, and the bid only becomes live once the bidder's partner explicitly agrees ("do you want to plunge?"). If declined, no bid was placed and the proposer bids again on the same turn. The proposal and the response are both public — ordinary events on the game log, visible to every seat, whether accepted or declined; this is table information, not a private channel between partners. On a made bid, the bidder's partner (not the bidder) names trump and leads the first trick.
  - **Splash**: bidder holds 3+ of the 7 doubles, bids 2+ marks, no partner confirmation needed. Otherwise the same shape as plunge (partner names trump and leads). Off by default.
  - **Sevens**: no trump and no suits. Everybody, the leader included, must play their tile closest to 7 pips, whatever was led; a player chooses only between tiles equally close. (Until this was corrected the engine made them follow suit. The source is the [Lechner Hall rules](http://texas42.net/lechnerhall.html), II.C.) The trick winner is whichever played tile has pip-sum closest to 7; ties go to whichever tied tile was played earliest (a later play must strictly beat the standing winner, not just match it).
  - **All-pass**: the dealer may not pass. If the other three seats have all passed, the dealer must place some legal bid.
- Resolved: **a bid in marks does not say what it is for.** Everybody hears a bid, so "2 marks, nello"
  would tell the table about the bidder's hand, for nothing if the bid is then beaten. Whoever wins the
  auction names the contract, choosing among those that the bid and their hand allow. Three consequences:
  - **Marks may be bid on trumps**, as standard. All 42 points are needed, for the marks bid. Without
    this, a bid in marks would still say "nello or sevens".
  - **Plunge is the exception**, and is named in the bid, because the partner is asked about it. The rule
    in code is `requires_partner_confirmation()`, not the contract's name.
  - **Splash is named after winning**, though its partner names the trump. That is two declarations: the
    bidder's contract, then the partner's suit.

  Whatever nobody is told includes the bidder who loses: nothing records what they had in mind.
- Resolved: enabling both `nello` and `nello_low` in the same game is legal, not a rule-set contradiction. They are two separately registered contracts, so the winner of the auction names the doubles ranking they want by naming the contract; nothing about the game state is ambiguous. A table that plays only one way simply enables only one.
- Resolved: marks-to-win is configurable per game, defaulting to 7.
- Resolved: player identity/account model. A player is an **opaque server-generated id** with a
  **unique username** and a **list of contact channels**, authenticated by username + password
  minting per-device bearer tokens (section 6.1). Three consequences worth stating, since each
  rules out a lighter option that was on the table:
  - The id is opaque rather than being the username, so usernames stay renameable and never get
    embedded in the event log, which is immutable by invariant 6.
  - Contacts are a list of `{kind, address, verified}` channels rather than a bare `email` field.
    Phase 4's notification Lambda branches on `kind`, so adding SMS or a chat DM is a new branch
    rather than a data migration — the same argument section 9 makes for `last_activity_at`.
    Nothing requires a player to have an email at all.
  - A bare API key shown once at signup was rejected: moving it to a second device means
    copy-pasting a secret by hand, and losing it strands the account with no recovery path, since
    there is no verified channel to recover through.
- Resolved: **an invite is a permission grant, not a seat reservation**, and any seated player may
  send one (section 6.2). The reservation model was rejected for making seat availability depend on
  two facts instead of one, in the single lobby operation where concurrency actually bites. There is
  no host role: the seats map has no creator field, and a casual game filling up by everyone pulling
  in whoever they know is the behaviour wanted anyway.
- Resolved: **`public` means browsable, not merely code-joinable** (sections 4.1, 6.2). A public
  table appears in `GET /games/open` through the sparse `OpenGames` GSI - the table's first
  secondary index - and leaves it when `start_game` removes the index attributes as it deals. The
  weaker reading, where public and invite-only differ only in whether the seat claim checks for an
  invite, was rejected as leaving no way to find a game at all: the code would still have to reach
  you by some channel outside the system. Accepted costs: one hot index partition, shardable later
  without a migration, and eventual consistency on the browse.
- Resolved: **saved rule sets are per-player, opaque-id, and copied on use** (section 5.1). Keying
  them by display name would make a rename a delete-and-recreate; referencing rather than copying
  would let a table's rules change under the players mid-game and would make an old game's log
  unreplayable against its own rules. The two prebuilt sets are read the same way.
- Resolved: **bot players are a client of the public API, not a server-side special case**
  (section 13), and are sequenced last.
- Resolved: **bots choose moves by Monte Carlo sampling** (section 13.2), not machine learning, an
  LLM or heuristics alone. A spike found it clearly stronger than its own heuristics and fast enough
  to run per move.
- Resolved: **the CLI is a client, not a component** (section 7). It imports nothing from
  `tricksy.games.texas42` or `tricksy.storage` and keeps its own seat and suit label tables, rather than importing
  the enums for a nicer rendering. The alternative saves a small duplicated name table and costs the
  only executable evidence for section 11's claim that a non-Python client loses nothing; a suit
  table cannot drift far, since the tile set is fixed by the game.
- Resolved: **the CLI is built on stdlib `argparse`**, with its HTTP client as its one dependency,
  declared in a `cli` optional extra so the Lambda bundle does not carry it. A command framework was
  considered and rejected on dependency count alone: nothing in the command set needs more than
  subparsers, and the runtime dependency list is currently three packages.
- Resolved: **the CLI mints a fresh idempotency key per invocation** rather than persisting one to
  reuse across a retry (section 7.2). Turn order already rules out the double-application case the
  persisted key would defend: after your move it is somebody else's turn, so a resubmission is
  rejected as out-of-turn. This is the same reasoning that makes a `409` non-retryable in section 6.
- Resolved: **a table's invites are readable by its players** (section 6.2), through
  `GET /games/{id}/invites`. This was a hole rather than a feature request: revocation is addressed
  by player id, and until this endpoint no read handed one out, so an invite could be sent but not
  taken back. Making the `DELETE` accept a username instead was rejected - the stored item is keyed
  by id, and a rename would then change what a URL means.
- Resolved: **the MVP CLI is dogfooded against a locally hosted API** (section 7.3), not a deployed
  one. Deploy scripting stays in Phase 5, where it was, rather than being pulled forward to give the
  CLI something to point at; `--api-url` is the only thing that changes when a real endpoint exists.
- Resolved: **notifications trigger on the `PLAYER#` item's transitions, not on new `EVENT#` items**
  (section 8). Earlier drafts of section 8 said to stream on plays and recompute the current player;
  section 13 already assumed the `is_my_turn` flip, and that reading wins. Every write already
  stamps `is_my_turn` and `status` onto the four `PLAYER#/GAME#` items in the move's own
  transaction, so the stream record naming the player is the notification, and the notifier never
  needs to read `STATE` - the item holding every hand. The rejected version would have had to, and
  would have stood up a second whose-turn-is-it implementation beside the engine's.
- Resolved: **Phase 4 is verified locally too**, the same answer section 7.3 gave for Phase 3.
  DynamoDB Local implements the Streams API, so a small poller can feed the real handler real
  records, and SES is one implementation of a sender protocol that a console sender also
  implements. Pulling stream and SES provisioning forward was rejected for the reason the same
  question was rejected for the CLI: it buys the phase nothing and costs it its focus.
- Resolved: **the deployment tool is AWS CDK, written in Python** (section 14), answering the
  "SAM/CDK/Terraform - pick one" this section's own Phase 5 entry carried. SAM covers a
  Lambda-and-API stack but not the alarms, budget and SES identities around it; Terraform means a
  second state store to look after. Python over TypeScript keeps this a one-language repository,
  which is worth more than CDK's better TypeScript ergonomics given that `ruff` and `mypy` then
  reach the infrastructure code for free.

## 13. Bot Players (post-MVP)

Four-handed partnership games need four people, and asynchronous play means a table can stall for
days on one absent seat. Bots that fill empty seats are the eventual answer. No bot is built yet;
this section fixes the shape, and ROADMAP.md Phase 6 breaks it into tasks. The target is a
competent casual player: reliably good bids and plays, not optimal ones.

**A bot is an ordinary player account.** A `PROFILE` item with `is_bot: true`, a player id, a
username, and a token - seated through the same join path as anybody else. Neither the rules engine,
the lobby, nor the repository learns that bots exist, and no seat is a special kind of seat. The
flag exists so clients can render "Bot Bertha" honestly and so a table can decline bots if it wants
to; nothing in the game logic branches on it.

**A bot plays through the public HTTP API**, authenticating with its own bearer token and acting on
exactly the `project()` output every other client gets. This is the load-bearing decision. An
in-process bot reading `GameState` directly would be a second consumer of hidden information
sitting next to the single gate of section 4.2 - and one that, by construction, can see every hand.
Keeping the bot outside means it *cannot* cheat, and that this is true by the same argument that
makes it true of the CLI, not by a separate audit.

### 13.1 What the view has to carry

The consequence is that the projected view must be sufficient to play from. An earlier version of
this section claimed it already was. It was not: `project()` treated the auction as public but never
put it in the view. Missing were every bid and pass, the winning bid (so during play nobody could
see whether the declarer needed 30 or 41), and a pending plunge (its partner was asked to accept or
decline without being told who proposed what, or for how many marks).

All of that is public at a real table, so adding it widened nothing hidden, and it was a gap for
human players as much as for bots. ROADMAP.md 6.1 closed it: the view carries `bids`, `pending_bid`
and `high_bid`, the last as a field of its own so that no client re-derives which bid outranks
which. `GameResponse` also gained the state `version`, which section 13.4 needs.

A declined plunge is there too, as `declined_bids` (ROADMAP.md 6.8). It changes nothing about the
auction, but the table heard it, and without it a refused bot would see the same position again and
propose again, forever.

### 13.2 The policy: sampling, not learning

The interface is `choose(view, house_rules, rng) -> move`, a pure function that returns one of the
view's own `legal_moves`. House rules are a separate argument because they sit beside `view` on
`GameResponse`, not inside it. Randomness is injected, as in the engine.

The method is determinized Monte Carlo:

1. **Sample** complete deals of the unseen tiles that are consistent with everything public: tiles
   already played, each seat's remaining tile count, suits a seat has shown it is void in, and the
   minimum doubles a plunge or splash bidder must have held.
2. **Play out** each sampled deal for each candidate move, with a cheap heuristic in all four seats.
   Each simulated seat uses only its own tiles and public ones.
3. **Pick** the move that most often makes the bid, or sets it when defending. Points break ties.

Bidding uses the same machinery, asking of every bid and of passing how often our side ends up
winning the hand. That needs the rest of the auction, so each sampled deal imagines it: the others
bid on a quick estimate of their hands, and whoever wins plays the hand out. It also never makes a
bid it expects to fail more often than not. A weak bid can look profitable as a bluff that pushes
the opponents higher, but a partner has to be able to believe a bid, and ruling bluffs out cost
nothing in tournaments.

Special contracts can stake more than one mark, so what is really compared is the chance each choice
leaves of winning the *game*, treating every later hand as an even contest for one mark. While
everything in sight is worth one mark, that is the same as winning the hand most often. Far behind,
the bot will gamble on a plunge it would otherwise refuse. Four rules shape how it bids them:

- **Each bid in marks is weighed for every contract it could be**, since it does not say which, and the bot
  decides again when it has won. On trumps that take all 42 points in at least seven deals in ten it bids
  a mark rather than points. That wins no more hands. It is so that a bot's mark bid does not always mean
  nello, though most still do: about four in five.
- **Only the fewest marks allowed.** Raising the stakes on every small edge is what the arithmetic
  above would suggest, and is not how anybody wants to be played with.
- **Somebody else's mark bid is taken on trust**, as likely to be made, and not played out. The
  sampled deals do not know what a bid says about the hand behind it, so a partner's mark would
  look hopeless and be bid over.
- **A plunge is proposed only when it looks worth it before the partner answers.** Even with all
  seven doubles it was made in under half the sampled deals, and with a typical four in about a
  quarter. Asking every time would be free on paper, since the partner can refuse, but nearly every
  answer would be no, and in a game played over days each question can cost a person hours. So bots
  propose mostly when far behind. Splash has the same shape, has no partner to stop it, and has to
  be likelier than not, so in practice they do not bid it.

This was chosen over the alternatives on evidence and fit. Machine learning would need a training
pipeline to reach a strength the target does not call for, and would need retraining for house-rule
variants that sampling simply takes as input. An LLM would be slower, costlier and less reliable at
exactly the counting this game rewards. Hand-written heuristics alone are the playout policy, and
measurably weaker than sampling on top of them.

A throwaway spike (standard contract, default rules, declarer always needing 30, identical deals
with the policies swapped between sides) measured how often each made its bid as declarer:

| Matchup (A vs B) | A declaring | B declaring | Deals |
|---|---|---|---|
| Heuristic vs uniform random | 74% | 28% | 1269 |
| 10 samples vs heuristic | 63% | 47% | 1269 |
| 40 samples vs 10 samples | 60% | 53% | 507 |

Hands its bidding estimate rated 60-80% likely to make 30 made it 64% of the time (n=594), and
those rated 80-100% made it 86% (n=285). On a laptop, a 40-sample opening lead took about 12 ms and
a 100-sample bid evaluation about 22 ms. The spike did not cover real auctions, special contracts,
other house rules or human opponents, so these numbers support the method and are not a promise
about the finished bot.

**Known weaknesses, accepted.** Sampling assumes the hidden tiles will become known later, so it
undervalues gathering information and never deliberately signals to a partner. The first version
also draws no inference from bids beyond hard requirements, nor from discards. Weighting sampled
deals by how well they explain the auction is the natural next step.

### 13.3 Where it lives

A new top-level package, `tricksy.bots`. It may import the rules from `tricksy.games`,
because rules are not secret, but nothing from `tricksy.storage`, and it never handles a real
`GameState`. An import test enforces the first, the same way `tricksy.cli` and
`tricksy.notifications` are checked; `choose` taking only the view enforces the second.

It carries its own fast simulator, because the engine's validation and immutable states are the
right trade for correctness and the wrong one for thousands of playouts per decision. The spike
managed about 24,000 heuristic hands per second against about 2,400 random ones through the engine;
the real simulator plays about 48,000 random ones on the same laptop.
A second implementation of the rules is a real cost, contained two ways: its lookup tables are
built by asking the engine's own `Contract` objects in what order tiles must be played to a lead
and which beat which, so only the condition for *making* each contract is written twice; and a test plays real hands
through both and requires identical legal moves, trick winners and results for every contract.

### 13.4 Driving it

Every write already stamps `is_my_turn` onto the four `PLAYER#` items (section 4.1), so a DynamoDB
Streams reaction on that flip is the natural trigger, reusing Phase 4's plumbing. Polling
`GET /players/me/games` is the fallback and is adequate for a game measured in hours. Two rules
make the trigger safe:

- **Keep playing until it is not your turn.** A flip alone is not enough. A seat that plays last to
  a trick and wins it leads the next one, so `is_my_turn` goes from true to true and no flip
  happens. One wake-up therefore loops: fetch, choose, submit, repeat.
- **Key every move to the version it was chosen from.** Streams delivers at least once, so two runs
  can hold the same position and choose different tiles. In that same win-and-lead-again case, the
  slower run's tile could be accepted as a legal but unintended lead. An `Idempotency-Key` built
  from the player id and `GameResponse.version` makes the second submission a no-op.

**Seating.** `POST /games/{id}/bots` puts a bot in a named seat. Anyone at the table may call it,
as anyone at the table may invite; on an invite-only table it is literally an invite followed by a
join. Filling a table automatically once it has sat idle is left to Phase 7's abandoned-game work.

There are three bot accounts, created once per table by `python -m tricksy.storage.bots`. Three is
the most a game can need, since whoever adds a bot holds a seat, and the same three play at every
table at once. They are ordinary players flagged `is_bot`, with a random password nobody knows and
no contact channels, so nobody can sign in as one and the notifier has nothing to send them. The
flag is copied into the seats map beside the username, so every client can say who is a bot. The
engine, lobby and repository never look at it.

A table may refuse them: `allow_bots: false` at creation. That is checked where a bot is added, not
where a seat is claimed. Inviting a bot by name is refused, because it would never answer.

**The runner.** `tricksy.runner` is the I/O around `tricksy.bots`: a Lambda of its own on the
table's stream, so that a slow or failing bot cannot hold up email. An event filter wakes it only
when some seat's turn starts, and it plays through the public API like any other client. Locally,
`python -m tricksy.runner.poll` asks the API which games are waiting instead of reading the stream.
With `--once` that is also the way to rescue a deployed game whose bot has failed for good, which
the runner's dead-letter alarm reports.

**There is no stored bot token.** The runner has access to the table, so it mints a token when a
turn starts and revokes it when the turn is over. The price is that access, and it is kept narrow:
the role may read and write `PLAYER#` and `TOKEN#` items and nothing under `GAME#`, where the hands
are. Being a stream consumer, the role can technically read the stream as well, but the filter hands
the function only `PLAYER#` items.

**The reads that decide things are strongly consistent**: token, lobby, state and idempotency
marker. A bot woken by a move that then read the game from just before it would conclude that it was
not its turn, and nothing would wake it again.

**Size.** Lambda allots CPU by memory. In a container limited to the CPU that 1024 MB gets, a bid
with every contract enabled took 0.19 s at the median and 0.31 s at worst; at 512 MB, 0.68 s and
1.09 s. No other decision was slower. That was on a laptop's cores, which are faster than Lambda's, so 1024 MB leaves room.

## 14. Deployment

Section 3's diagram is the target, and this section is what provisioning it means. ROADMAP.md 5.1-5.6 and
8.7 built it.

**AWS CDK in Python, in an `infra/` directory**, resolving the "pick one" section 10 carried. One
stack, one region, one environment, deployed by hand with `cdk deploy`. There is one operator, and
a pipeline plus a staging environment would buy nothing that the fast suite and the DynamoDB Local
integration suite do not already catch. A CI deploy is Phase 7's, added when deploying by hand is
demonstrably annoying rather than in anticipation of it.

The stack is small: the `Tricksy` table, four Lambda functions from one bundle
(`tricksy.api.lambda_handler.handler` behind an API Gateway HTTP API;
`tricksy.notifications.handler.lambda_handler` and `tricksy.runner.handler.lambda_handler`, each
behind its own DynamoDB Streams event-source mapping with a dead-letter queue; and
`tricksy.notifications.turn_emails.lambda_handler` behind the delayed queue of section 8), the IAM to connect them, SES identities, log retention, a handful of alarms
and a monthly budget. The table is deployed with `RETAIN`, point-in-time recovery and deletion
protection, which is the difference between the real one and the one a test fixture creates.

**The table is therefore defined twice** - `tricksy.storage.schema.create_table` for local runs and
tests, the stack for AWS - because `create_table` is written as literal boto3 kwargs to satisfy
boto3-stubs' overloads and cannot be splatted into a CDK construct. A synthesized-template parity
test is what keeps the two honest, in preference to contorting either side into feeding the other.

**SES is the one real external constraint.** A new account's SES is in the *sandbox*: it delivers
only to addresses that have themselves been verified, capped at 200 messages a day. That is
sufficient to dogfood a four-player game and insufficient to let a stranger sign up. Leaving the
sandbox is a support request that in practice wants a verified sending domain behind it, so **the
one thing a domain is needed for is emailing players who did not verify their own address**. The
sending identity is therefore the from-address's whole domain, verified by Easy DKIM records the
stack writes into its Route 53 zone, rather than a single address: it needs no inbox at a
`noreply@` address, signs every message, and is already the verified domain that support request
wants. Recipient addresses stay per-address identities, which exist only for the sandbox. The
API needs none of its own: an `execute-api` URL is a working endpoint, and section 7.3 already committed to a
real one being a `--api-url` change and nothing else. A custom domain for the API is therefore
cosmetic and deliberately out of scope.

**The website is one CloudFront distribution over two origins**: a private S3 bucket with the built files,
and the HTTP API under `/api/*`. That is what gives the page and the API one origin (section 11.2).

- **The stack is always in `us-east-1`**, the only region CloudFront takes certificates from. The
  alternative was a second stack there just for the certificate, for no benefit to a game played over
  hours.
- **Two small CloudFront Functions rewrite paths**: one removes `/api`, and one gives the page to any address
  that is not a file. CloudFront's own way of doing the second, replacing error responses, applies to the
  whole distribution and would turn the API's 404s into the page.
- **Assets are uploaded before the page that names them, and old ones are kept**, so neither a new visitor
  nor somebody with the old page open is ever missing one.
- It must behave as `web/nginx.conf` does, since that is what the browser tests run against. A test compares
  their headers.

**A note on TTL**, since deployment is when a table starts accumulating rows nobody deletes. The
`VERIFY#` and `RESET#` items carry `expires_at` as an ISO-8601 string, which DynamoDB TTL cannot
read, so an unredeemed token currently lives forever. Phase 5 adds a numeric attribute for TTL to
key on, alongside rather than instead of `expires_at`: TTL deletion is best-effort and can lag by
up to 48 hours, so it is housekeeping and must never be what stands between an expired token and a
redemption. The application-level expiry check in `accounts.py` stays the authority.

Deliberately absent, and each a thing to add when operating this asks for it rather than now: a
deploy pipeline, a second environment, a custom API domain, X-Ray, dashboards, custom metrics, and
a structured-logging framework.

## 15. Spades, the second game (in progress)

People and bots can play a whole game through the API, the CLI or the website, which does not offer it to everybody
yet (section 15.3). ROADMAP.md Phase 9 has the steps. Four players in two
partnerships, seated as in 42, so the lobby, invitations and emails work as they are.

### 15.1 The rules

From [Pagat's page on spades](https://www.pagat.com/auctionwhist/spades.html), except the losing score, which
is a house rule of ours.

- 13 cards each. The player to the dealer's left bids first, then leads first. The deal passes to the left.
- One round of bids, 0 to 13, with no passing. **A bid of 0 is nil**; with nil off, the least is 1.
- Follow suit if possible. Spades may not be led until one has been played on another suit, or the leader has
  nothing else. This covers the first lead too.
- A side's bid is its two bids added up. Made, it is worth 10 a trick, plus 1 for each extra trick (a bag).
  Missed, it costs 10 a trick bid.
- Nil is worth 100 on its own, won or lost. The tricks of a failed nil do not help the partner's bid, but they
  are bags, even when the partner's bid is missed. Two nils on one side are each worth their own 100.
- A spade led from a hand with nothing else does not count as played on another suit, so spades stay unbroken.
- Every tenth bag costs 100, and the count carries on from there. Bags have a count of their own and are never
  read off the last digit of the score.
- The game ends when a side reaches the target or falls to the losing score. The higher score wins, and a tie
  means another hand, at the losing score as at the target.
- All 13 tricks are always played, because bags count to the end. A 42 hand stops once it is decided.

| House rule | Default | Choices |
|---|---|---|
| `points_to_win` | 500 | 100 to 1000 |
| `nil` | on | on, off |
| `bags_per_penalty`, `bag_penalty` | 10, 100 | 5 to 20 bags, and 0 to 200 points; a penalty of 0 turns it off |
| `losing_score` | none | none, or -100 to -1000 |
| `deck` | `standard` | `jokers`: big, little, 2♠, A♠ and down. `jokers_and_deuces`: big, little, 2♦, 2♠, A♠ and down |
| `lowest_club_leads` | off | on: whoever holds the 2♣, or the 3♣ in a deck without it, leads it to the first trick |
| `blind_nil_behind` | none | none, or 0 to 500 (usually 100): how far behind a side must be to bid blind nil |

Both decks with jokers leave out 2♣ and 2♥, to stay at 52 cards. The jokers, and 2♦ in the last, are spades in
every way, including for following suit. The prebuilt rule sets are `spades-default` and `spades-jokers`.

With `lowest_club_leads` the bidding still starts at the dealer's left, and the rest of the first trick is an ordinary
one: somebody without a club may play a spade, which wins it and breaks spades.

**Blind nil** is a nil bid by a player who has not seen their hand, and is worth 200, won or lost. With
`blind_nil_behind` a player whose side is at least that many points behind gets no hand in their view, only
`hand_is_hidden`, until they have either bid it or taken a turn to look (`LOOK`). Looking gives it up. The order of
bidding stays as it is, and what the table is told is the same whether somebody has looked or not. It does not depend
on `nil`: either may be on without the other.

**Being added** (ROADMAP.md Phase 10): passing cards to a partner, off by default.

- `passing` is off, `nil` or `every_hand`. With `nil`, cards are exchanged after the bidding: whoever bid nil gives
  first, and their partner has seen those before giving the same number back. With `every_hand`, all four pass before
  the bidding, and nobody sees what they were given until their partner has passed too. Somebody bidding blind nil then
  has to say so before the passing, since choosing what to pass means looking.
- How many cards are passed is a house rule, from 1 to 3. How many when a partner has bid blind nil is another, also
  from 1 to 3, or else the same as usual.

**Left for later**: solo play, and tables of other sizes. Playing a forced card automatically would shorten a hand
of 56 turns, but could reveal what somebody holds, so it needs its own decision.

### 15.2 How the code takes a second game

**One adapter per layer, looked up by `kind`.** A single `Game` object would have to know about storage and HTTP,
which the engine may not (invariant 1). Each layer has its own small table instead, and a test checks that every
kind is in all of them.

| Layer | What each game supplies |
|---|---|
| `games/<kind>/`, in `games/registry.py` | what `games/engine.py` asks for: `new_game`, `apply_move`, `project`, `review`, `validate_house_rules`, the way from moves to events and back, prebuilt rule sets, and `standing(state)`: who is playing, whose turn it is, whether the game is over, and the scores by label |
| `storage/codecs/<kind>.py` | encoding and decoding of state, house rules and events |
| `api/kinds/<kind>.py` | request models for moves and house rules, the answer to `GET /house-rules`, and the errors only this engine raises |
| `bots/<kind>/` | `choose(view, house_rules, rng)` |
| `cli/kinds/<kind>.py` | rendering, and parsing of `bid`, `play` and the house-rule flags |
| `web/src/games/<kind>/` | table, review, playback steps, announcements, rules form and summary |

- **A game's module is its adapter.** Each table maps a `kind` to a module or package, and a `Protocol` beside the
  table says what it must have, which mypy checks. There are no adapter classes. States, moves and rules are `Any`
  between the layers, since whoever holds one only hands it back to the same game, and real types within each.
- **The engines share no rules.** Spades has its own `Seat`, state and trick code. Only what is neutral moves up
  into `tricksy.games`: `PlayerId`, `GameId`, the base errors and the `Engine` protocol.
- **A game may have no bots**, and then its tables are made with `allow_bots: false` whatever was asked for, so that
  no bot can hold one up. Such a table never takes any, even once the game has bots.
- Nothing outside those tables may branch on `kind`. An item without one is a game of 42.
- `POST /games/{id}/moves` has to read the table before it knows which moves are valid, so it checks the body
  itself, with the same 422 as before. A request about a table the caller cannot play at is refused before its body
  is looked at.
- **Bots keep the method of section 13.2 but not its question**: see section 15.4.

### 15.3 Hidden until it is finished

Steps are merged as they are done, so until the last one **the website offers spades only to somebody who asks
for it in the address**: `?spades=on` on any page. The browser remembers it, since links within the site do not
carry it along, and `?spades=off` puts it back.

- **It hides the offer, not the game.** Off, "New table" does not ask which game, and the lists of open tables and
  rule sets have only 42's. Somebody invited to a spades table, or sent a link to one, can play at it regardless:
  otherwise an invitation would lead to a page that says nothing.
- **It is not a permission.** The server neither knows of it nor checks it. `kind` is an ordinary argument to the API,
  and `--game spades` to the CLI, where nobody meets it by accident.
- `useOffered()` in `web/src/games/offered.ts` is the one place that answers which games are offered, so that turning
  spades on for everybody is a change to it alone.

### 15.4 The bot

It samples deals and plays them out, as 42's does (section 13.2), and shares its sampler. What differs is what it
asks of the result, and what it reads into the bids.

- **Every choice is judged by the chance it leaves of winning the game.** A hand of spades is not simply won or lost.
  The engine's own functions score the hand, and the new score is turned into a chance from the lead, the bags held,
  each priced at its share of a penalty, and how many hands are likely to be left. Avoiding bags, and gambling on a
  nil when behind, follow from that and are not rules of their own.
- **A bid says something about the hand behind it.** Four times as many deals are drawn as are needed, and kept in
  proportion to how well each hand explains the bid made on it.
- **Playouts play to the bids.** A side takes tricks while it needs them or can still set the other, and ducks after
  that. A nil is kept, a partner's covered and an opponent's attacked. The attack matters most: with a weak one the
  bot forecasts nils that real opponents would break.
- **It does not bid what it expects to miss**, as in 42, since a partner takes a bid at its word. Nil is exempt.
- **A blind nil is weighed over hands it might have.** It deals itself one with everybody else's, and compares bidding
  blind with bidding on that hand as anybody would. That makes blind nil rare, and mostly for a game about to be lost
  that 200 points could save. Somebody else's blind nil says nothing of their hand.

It imagines 100 deals for a card and 200 for a bid. On a laptop a bid takes about 85 ms and a card about 12 ms. It has
the weaknesses section 13.2 accepts: it does not signal, and it draws nothing from discards.
