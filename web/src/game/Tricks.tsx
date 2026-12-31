import type { ReactNode } from "react";
import type { ShownTrick } from "./Felt";
import styles from "./Tricks.module.css";
import { atStart } from "./words";

interface Props {
  tricks: ShownTrick[];
  name: (seat: number) => string;
  draw: (piece: string) => ReactNode;
  say?: ((piece: string) => string) | undefined;
}

/** Finished tricks in small, with who took each. */
export function Tricks({ tricks, name, draw, say = (piece) => piece }: Props) {
  return (
    <ol className={styles.tricks}>
      {tricks.map((trick) => (
        <li key={trick.plays[0]?.piece}>
          <span className={styles.row}>
            {trick.plays.map(({ seat, piece }) => (
              <span
                key={piece}
                role="img"
                aria-label={`${name(seat)} ${say(piece)}`}
                data-won={seat === trick.winner || undefined}
              >
                {draw(piece)}
              </span>
            ))}
          </span>
          {trick.winner !== null && <span>{atStart(name(trick.winner))}</span>}
        </li>
      ))}
    </ol>
  );
}
