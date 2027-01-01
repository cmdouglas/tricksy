import { type ReactNode, useState } from "react";
import type { Move, View } from "../api";
import { FaceDown, Hand, type HandProps } from "./Hand";
import type { TurnProps } from "./TablePage";
import styles from "./Turn.module.css";
import { atStart } from "./words";

/** A way to play a piece. */
interface Play {
  piece: string;
  move: Move;
  /** What tells it from another way to play the same piece: "sixes". */
  as?: string | undefined;
}

interface Props
  extends TurnProps,
    Pick<HandProps, "hand" | "noun" | "draw" | "say" | "turned" | "layout"> {
  /** Which of the player's seats this is, since a hand's layout is kept by seat. */
  seat: number;
  status: string;
  isMine: boolean;
  plays: Play[];
  /** In place of the hand, if the player may not see it yet. */
  faceDown?: { count: number; back: ReactNode } | false;
  /** Whatever else they can do now. It is drawn afresh at each version. */
  children: ReactNode;
}

/**
 * The player's hand and whatever they can do now. It offers what is in `legal_moves` and nothing
 * else, and it takes two presses to play, or a drag to the table, since nothing can be taken back.
 */
export function Turn(props: Props) {
  const { game, version, seat, status, isMine, plays, busy, onMove, middle, onAim } = props;
  const { hand, noun, draw, say = (piece) => piece, turned, layout, faceDown, children } = props;
  const playable = new Set(plays.map((play) => play.piece));
  // A new version is a new question, so what was picked for the last one is forgotten.
  const [picked, setPicked] = useState({ version, piece: "" });
  // With only one piece to play, there is nothing to pick.
  const only = playable.size === 1 ? plays[0]?.piece : undefined;
  const chosen = (picked.version === version && picked.piece) || only;
  const ways = plays.filter((play) => play.piece === chosen);

  function drop(piece: string) {
    const [way, another] = plays.filter((play) => play.piece === piece);
    if (way && !another) return onMove(way.move);
    // It can lead as either end, and only the player knows which.
    setPicked({ version, piece });
    return null;
  }

  return (
    <section className={styles.turn} aria-label="Your hand">
      <p role="status" className={styles.status} data-mine={isMine || undefined}>
        {status}
      </p>
      {faceDown ? (
        <FaceDown {...faceDown} noun={noun} layout={layout} />
      ) : (
        <Hand
          game={`${game}.${seat}`}
          hand={hand}
          noun={noun}
          draw={draw}
          say={say}
          turned={turned}
          layout={layout}
          playable={playable}
          picked={chosen}
          busy={busy}
          onPick={(piece) => setPicked({ version, piece })}
          middle={middle}
          onAim={onAim}
          onDrop={drop}
        />
      )}
      {plays.length > 0 && (
        <div className={styles.actions}>
          {ways.length === 0 && <span>{`Pick a ${noun}, or drag it to the table.`}</span>}
          {ways.map(({ piece, move, as }) => (
            <button key={as ?? piece} type="button" disabled={busy} onClick={() => onMove(move)}>
              Play {say(piece)}
              {as && ` as ${as}`}
            </button>
          ))}
        </div>
      )}
      {children}
    </section>
  );
}

/** Who is to do what, and who took the last trick if they are about to lead. */
export function statusOf(
  view: Omit<View, "completed_tricks"> & { completed_tricks: { winner: number | null }[] },
  name: (seat: number) => string,
  /** "to bid". */
  task: (isMine: boolean) => string,
): string {
  if (view.to_act === null) return "";
  // No moves means that this is a moment being played back.
  const isMine = view.to_act === view.seat && view.legal_moves.length > 0;
  const winner = isLeading(view) ? view.completed_tricks.at(-1)?.winner : null;
  const before = winner == null ? "" : `${atStart(name(winner))} took the trick. `;
  const what = view.phase === "PLAYING" ? (isLeading(view) ? "to lead" : "to play") : task(isMine);
  return before + (isMine ? `Your turn ${what}.` : `Waiting for ${name(view.to_act)} ${what}.`);
}

const isLeading = (view: Pick<View, "current_trick">) => !view.current_trick?.plays.length;
