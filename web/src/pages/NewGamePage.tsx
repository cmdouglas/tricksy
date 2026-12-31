import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { api, type NewGame, type Person, type ReviewVisibility, type Visibility } from "../api";
import { explain } from "../errors";
import { Invited, PlayerSearch } from "../game/PlayerSearch";
import { gameKey, gamesKey } from "../game/queries";
import { DEFAULT_KIND, kindNamed } from "../games";
import { useOffered } from "../games/offered";
import { PageTitle } from "../live/turns";
import { ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import { RulesSummary } from "../rules/RulesSummary";
import styles from "./NewGamePage.module.css";

/** What has been filled in, which goes along to writing a rule set and comes back again. */
export interface Draft {
  game: string;
  /** Empty for the default. */
  rules: string;
  visibility: Visibility;
  /** `null` until it is chosen, since what is usual depends on who can join. */
  reviews: ReviewVisibility | null;
  invites: Person[];
}

const EMPTY: Draft = {
  game: DEFAULT_KIND,
  rules: "",
  visibility: "public",
  reviews: null,
  invites: [],
};

/** The most that the server takes with a new table. More can be invited from the table itself. */
const MOST_INVITES = 10;

export function NewGamePage() {
  const { state } = useLocation();
  const [draft, setDraft] = useState<Draft>(state?.draft ?? EMPTY);
  const change = (part: Partial<Draft>) => setDraft((now) => ({ ...now, ...part }));
  const offered = useOffered();
  // One that is no longer offered may have been chosen before.
  const game = offered.includes(draft.game) ? draft.game : DEFAULT_KIND;
  const { rules, visibility, invites } = draft;
  const reviews = draft.reviews ?? (visibility === "invite_only" ? "private" : "public");

  const navigate = useNavigate();
  const client = useQueryClient();
  const ruleSets = useQuery(ruleSetsQuery).data?.filter((set) => set.kind === game);
  // The first is the default. A set may have been deleted since it was chosen.
  const chosen = ruleSets?.find((set) => set.rule_set_id === rules) ?? ruleSets?.[0];
  const create = useMutation({
    mutationFn: (game: NewGame) => api.createGame(game),
    onSuccess: (game) => {
      client.setQueryData(gameKey(game.game_id), game);
      void client.invalidateQueries({ queryKey: gamesKey });
      navigate(`/games/${game.game_id}`, { replace: true });
    },
    // The rules may have been deleted on another device. Saying what went wrong does not wait for this.
    onError: () => void client.invalidateQueries({ queryKey: ruleSetsKey }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate({
      kind: game,
      rule_set_id: chosen?.rule_set_id,
      visibility,
      review_visibility: reviews,
      invites: invites.map((person) => person.username),
    });
  }

  return (
    <div className={`panel ${styles.page}`}>
      <PageTitle text="New table" />
      <h1>New table</h1>
      <form onSubmit={submit}>
        {offered.length > 1 && (
          <Choice
            title="Game"
            name="game"
            value={game}
            options={offered.map((kind) => {
              const { name = kind, about = "" } = kindNamed(kind) ?? {};
              return [kind, name, about];
            })}
            // Rules are for one game only.
            onChange={(value) => change({ game: value, rules: "" })}
          />
        )}
        <div className="field">
          <label htmlFor="rules">House rules</label>
          <select
            id="rules"
            value={chosen?.rule_set_id ?? ""}
            onChange={(event) => change({ rules: event.target.value })}
          >
            {/* A table can be started before these arrive, or if they never do. */}
            {ruleSets?.map((set) => (
              <option key={set.rule_set_id} value={set.rule_set_id}>
                {set.prebuilt ? `${set.name} rules` : set.name}
              </option>
            )) ?? <option value="">Default rules</option>}
          </select>
          {chosen && <RulesSummary of={chosen} />}
          <Link
            to={`/rules/new?game=${game}`}
            state={{ draft }}
            // So that the browser's own way back also finds it as it was.
            onClick={() => navigate(".", { replace: true, state: { draft } })}
          >
            Write a new rule set
          </Link>
        </div>
        <Choice
          title="Who can join"
          name="visibility"
          value={visibility}
          options={[
            ["public", "Anybody", "It is listed as an open table, and its link lets people in."],
            ["invite_only", "Only people I invite", "Nobody else can see it or take a seat."],
          ]}
          onChange={(value) => change({ visibility: value })}
        />
        <Choice
          title="Who can review it once it is finished"
          name="reviews"
          value={reviews}
          options={[
            ["public", "Anybody", "Any player with its link can go through every hand."],
            ["private", "Only the players", "Nobody else can see how the hands went."],
          ]}
          onChange={(value) => change({ reviews: value })}
        />
        <small>Neither of these can be changed once the table is started.</small>
        <fieldset className={styles.invites}>
          <legend>Invite players</legend>
          <Invited
            people={invites}
            onRemove={(person) =>
              change({ invites: invites.filter((p) => p.player_id !== person.player_id) })
            }
          />
          {invites.length < MOST_INVITES && (
            <PlayerSearch
              chosen={invites.map((person) => person.player_id)}
              onChoose={(person) => change({ invites: [...invites, person] })}
            />
          )}
        </fieldset>
        {create.error && (
          <p role="alert" className="error">
            {explain(create.error, {
              RULE_SET_NOT_FOUND: "Those rules have been deleted. Choose others.",
              PLAYER_NOT_FOUND: "Somebody you invited no longer has an account.",
            })}
          </p>
        )}
        <div className={styles.actions}>
          <button type="submit" disabled={create.isPending}>
            Start the table
          </button>
          <Link to="/">Cancel</Link>
        </div>
      </form>
    </div>
  );
}

function Choice<Value extends string>(props: {
  title: string;
  name: string;
  value: Value;
  options: [value: Value, label: string, help: string][];
  onChange: (value: Value) => void;
}) {
  return (
    <fieldset className={styles.choice}>
      <legend>{props.title}</legend>
      {props.options.map(([value, label, help]) => (
        <div key={value}>
          <label>
            <input
              type="radio"
              name={props.name}
              checked={value === props.value}
              aria-describedby={`${props.name}-${value}`}
              onChange={() => props.onChange(value)}
            />
            {label}
          </label>
          <small id={`${props.name}-${value}`}>{help}</small>
        </div>
      ))}
    </fieldset>
  );
}
