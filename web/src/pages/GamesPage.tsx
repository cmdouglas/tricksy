import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { api, type GameSummary } from "../api";
import { Problem } from "../components/Problem";
import { gameKey } from "../game/queries";
import { SEATS } from "../game/words";
import styles from "./GamesPage.module.css";

/** The groups to show, the ones that want something from the player first. */
const GROUPS: readonly { title: string; holds: (game: GameSummary) => boolean }[] = [
  { title: "Your turn", holds: (game) => game.status === "ACTIVE" && game.is_my_turn },
  { title: "Waiting for somebody else", holds: (g) => g.status === "ACTIVE" && !g.is_my_turn },
  { title: "Waiting for players", holds: (game) => game.status === "WAITING" },
  { title: "Finished", holds: (game) => game.status === "COMPLETE" },
];

export function GamesPage() {
  const games = useQuery({ queryKey: ["games"], queryFn: api.myGames, refetchInterval: 10_000 });
  return (
    <div className={styles.page}>
      <title>Your games - Tricksy</title>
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
  const create = useMutation({
    // Any seat will do: the others are the same until somebody sits in one.
    mutationFn: () => api.createGame(0),
    onSuccess: (game) => {
      client.setQueryData(gameKey(game.game_id), game);
      navigate(`/games/${game.game_id}`);
    },
  });

  function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code"));
    navigate(`/games/${encodeURIComponent(code.trim().toUpperCase())}`);
  }

  return (
    <div className={styles.start}>
      <button type="button" disabled={create.isPending} onClick={() => create.mutate()}>
        Start a table
      </button>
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
