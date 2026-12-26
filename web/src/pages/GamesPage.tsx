import { useQuery } from "@tanstack/react-query";
import { api, type GameSummary } from "../api";
import { Problem } from "../components/Problem";
import styles from "./GamesPage.module.css";

const SEATS = ["North", "East", "South", "West"];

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

function Group({ title, games }: { title: string; games: GameSummary[] }) {
  if (games.length === 0) return null;
  return (
    <section>
      <h2>{title}</h2>
      <ul className={styles.games}>
        {games.map((game) => (
          <li key={game.game_id} className={styles.game}>
            <span className={styles.code}>{game.game_id}</span>
            <span>You are {SEATS[game.seat]}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
