import { Link } from "react-router";
import type { GameEntry } from "../api";
import { kindNamed, labelOf } from "../games";
import styles from "./GameGroups.module.css";
import { otherSide, points, SEATS, sideOf } from "./words";

/** In the order that the server lists them, so that a group never starts again further down. */
const GROUPS: readonly { title: string; holds: (game: GameEntry) => boolean }[] = [
  { title: "Your turn", holds: (game) => game.status === "ACTIVE" && game.is_my_turn },
  { title: "Waiting for somebody else", holds: (g) => g.status === "ACTIVE" && !g.is_my_turn },
  { title: "Waiting for players", holds: (game) => game.status === "WAITING" },
  { title: "Finished", holds: (game) => game.status === "COMPLETE" },
];

export function GameGroups({ games }: { games: GameEntry[] }) {
  return GROUPS.map(({ title, holds }) => ({ title, held: games.filter(holds) }))
    .filter(({ held }) => held.length > 0)
    .map(({ title, held }) => (
      <section key={title}>
        <h2>{title}</h2>
        <ul className={styles.games}>
          {held.map((game) => (
            <li key={game.game_id}>
              <Entry game={game} />
            </li>
          ))}
        </ul>
      </section>
    ));
}

/** The player's own side first, as at the table. */
function Entry({ game }: { game: GameEntry }) {
  const us = sideOf(game.seat);
  const { scores } = game;
  const label = labelOf(game.kind);
  const result =
    game.status === "COMPLETE" &&
    scores &&
    (scores[us] > scores[otherSide(us)] ? "You won" : "You lost");
  return (
    <Link to={`/games/${game.game_id}`} className={styles.entry}>
      <span className={styles.top}>
        <span>
          <span className="code">{game.game_id}</span>
          {label && <span className={styles.kind}>{label}</span>}
        </span>
        {result && (
          <span className={styles.result} data-won={result === "You won"}>
            {result}
          </span>
        )}
      </span>
      {[us, otherSide(us)].map((side) => (
        <span key={side} className={styles.team}>
          <span className={styles.names}>
            {playersOn(game, side).map((name, i) => (
              <span key={SEATS[i]}>
                {i > 0 && " & "}
                {name ?? <i>open seat</i>}
              </span>
            ))}
          </span>
          {scores && (
            <span className={styles.score}>
              {(kindNamed(game.kind)?.scoreName ?? points)(scores[side])}
            </span>
          )}
        </span>
      ))}
    </Link>
  );
}

/** Usernames, the player's own first, with nothing for a seat that is still open. */
function playersOn({ seats, seat_count, seat: mine }: GameEntry, side: ReturnType<typeof sideOf>) {
  return Array.from({ length: seat_count }, (_, i) => (mine + i) % seat_count)
    .filter((seat) => sideOf(seat) === side)
    .map((seat) => seats.find((s) => s.seat === seat)?.username);
}
