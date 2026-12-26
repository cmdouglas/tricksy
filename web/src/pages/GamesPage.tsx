import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { api, type GameSummary } from "../api";
import { Problem } from "../components/Problem";
import { gameKey, gamesQuery } from "../game/queries";
import { SEATS } from "../game/words";
import { PageTitle } from "../live/turns";
import { ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import styles from "./GamesPage.module.css";

/** The groups to show, the ones that want something from the player first. */
const GROUPS: readonly { title: string; holds: (game: GameSummary) => boolean }[] = [
  { title: "Your turn", holds: (game) => game.status === "ACTIVE" && game.is_my_turn },
  { title: "Waiting for somebody else", holds: (g) => g.status === "ACTIVE" && !g.is_my_turn },
  { title: "Waiting for players", holds: (game) => game.status === "WAITING" },
  { title: "Finished", holds: (game) => game.status === "COMPLETE" },
];

export function GamesPage() {
  const games = useQuery(gamesQuery);
  return (
    <div className={styles.page}>
      <PageTitle text="Your games" />
      {games.data ? (
        <>
          <h1>Your games</h1>
          <Start />
          {games.data.length === 0 && <p>You are not in any games yet.</p>}
          {GROUPS.map(({ title, holds }) => (
            <Group key={title} title={title} games={games.data.filter(holds)} />
          ))}
        </>
      ) : (
        games.isError && <Problem onRetry={games.refetch} />
      )}
    </div>
  );
}

function Start() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const ruleSets = useQuery(ruleSetsQuery).data;
  const create = useMutation({
    // Any seat will do: the others are the same until somebody sits in one.
    mutationFn: (rules: string | undefined) => api.createGame(0, rules),
    onSuccess: (game) => {
      client.setQueryData(gameKey(game.game_id), game);
      navigate(`/games/${game.game_id}`);
    },
    // The rules may have been deleted on another device. Saying what went wrong does not wait for this.
    onError: () => void client.invalidateQueries({ queryKey: ruleSetsKey }),
  });

  function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const rules = new FormData(event.currentTarget).get("rules");
    create.mutate(rules ? String(rules) : undefined);
  }

  function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code"));
    navigate(`/games/${encodeURIComponent(code.trim().toUpperCase())}`);
  }

  return (
    <div className={styles.start}>
      <form onSubmit={start}>
        <select name="rules" aria-label="Rules for the table">
          {/* A table can be started before these arrive, or if they never do. */}
          {ruleSets ? (
            ruleSets.map((set) => (
              <option key={set.rule_set_id} value={set.rule_set_id}>
                {set.prebuilt ? `${set.name} rules` : set.name}
              </option>
            ))
          ) : (
            <option value="">Default rules</option>
          )}
        </select>
        <button type="submit" disabled={create.isPending}>
          Start a table
        </button>
      </form>
      <form onSubmit={open}>
        <input
          name="code"
          aria-label="Table code"
          placeholder="Table code"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          required
        />
        <button type="submit" className="quiet">
          Open
        </button>
      </form>
      <p>
        <Link to="/rules">House rules</Link>
      </p>
      {create.isError && <p role="alert">Could not start a table. Try again in a moment.</p>}
    </div>
  );
}

function Group({ title, games }: { title: string; games: GameSummary[] }) {
  if (games.length === 0) return null;
  return (
    <section>
      <h2>{title}</h2>
      <ul className={styles.games}>
        {games.map((game) => (
          <li key={game.game_id}>
            <Link to={`/games/${game.game_id}`}>
              <span className="code">{game.game_id}</span>
              <span>You are {SEATS[game.seat]}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
