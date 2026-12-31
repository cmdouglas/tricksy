import { type ReactNode, type RefObject, useEffect, useRef } from "react";
import type { Game, View } from "../api";
import { animate } from "./animate";
import styles from "./Felt.module.css";
import type { Aim } from "./Hand";
import { atStart } from "./words";

/** A trick of tiles or of cards, each by its name. */
export interface ShownTrick {
  plays: { seat: number; piece: string }[];
  winner: number | null;
}

const PLACES = ["bottom", "left", "top", "right"] as const;

type Seen = Pick<View, "seat" | "dealer" | "to_act">;

/** Play passes to the left, so each seat after the player's own is one place further round. */
const placeOf = (seat: number, view: Seen) => PLACES[(seat - view.seat + 4) % 4] ?? "bottom";

export interface FeltProps {
  game: Pick<Game, "seats">;
  view: Seen;
  name: (seat: number) => string;
  trick: ShownTrick | undefined;
  /** Whether everybody has played to `trick`. */
  isOver: boolean;
  draw: (piece: string) => ReactNode;
  /** Names a piece, if not by the name that the server has for it. */
  say?: ((piece: string) => string) | undefined;
  /** Something to say beside the trick. */
  note?: ReactNode;
  middle?: RefObject<HTMLDivElement | null>;
  aim?: Aim;
  /** Leaves a finished trick where it is, and does not have its winner gather it in. */
  stays?: boolean;
  /** Something to show with a seat. */
  under?: (seat: number) => ReactNode;
  /** Something to show in the middle, apart from a trick. */
  children?: ReactNode;
}

/** The table itself, seen from `view.seat`: who sits where, and the trick between them. */
export function Felt({ children, ...props }: FeltProps) {
  const { game, view, name, trick, middle, aim, under } = props;
  return (
    <div className={styles.felt}>
      {game.seats.map(({ seat, is_bot }) => (
        <div
          key={seat}
          className={styles.seat}
          data-place={placeOf(seat, view)}
          data-to-act={seat === view.to_act || undefined}
        >
          <strong>{atStart(name(seat))}</strong>
          <span className={styles.notes}>
            {placeOf(seat, view) === "top" && <span>partner</span>}
            {is_bot && <span>bot</span>}
            {seat === view.dealer && <span>dealer</span>}
          </span>
          {under?.(seat)}
        </div>
      ))}
      <div ref={middle} className={styles.middle} data-aim={aim ?? undefined}>
        {trick && <TrickOnTable {...props} key={trick.plays[0]?.piece} trick={trick} />}
        {children}
      </div>
    </div>
  );
}

/** How long, in milliseconds, a piece takes to land, as in the CSS, and then a finished trick is left. */
const LANDING = 180;
const LOOK = 300;

function middleOf(element: Element) {
  const { x, y, width, height } = element.getBoundingClientRect();
  return { x: x + width / 2, y: y + height / 2 };
}

function TrickOnTable({
  trick,
  isOver,
  stays,
  view,
  name,
  draw,
  say = (piece) => piece,
  note,
}: Omit<FeltProps, "trick" | "game"> & { trick: ShownTrick }) {
  const pieces = useRef<HTMLDivElement>(null);
  const winner = isOver && !stays && trick.winner !== null ? placeOf(trick.winner, view) : null;

  // Once everybody has seen the last piece, whoever took the trick gathers it in.
  useEffect(() => {
    if (!winner) return;
    const seat = pieces.current
      ?.closest(`.${styles.felt}`)
      ?.querySelector(`.${styles.seat}[data-place="${winner}"]`);
    if (!pieces.current || !seat) return;
    const [from, to] = [middleOf(pieces.current), middleOf(seat)];
    const gathering = animate(
      pieces.current,
      {
        translate: ["0px 0px", `${to.x - from.x}px ${to.y - from.y}px`],
        scale: [1, 0.3],
        opacity: [1, 1, 0],
      },
      { delay: LANDING + LOOK, duration: 400, easing: "ease-in", fill: "forwards" },
    );
    return () => gathering?.cancel();
  }, [winner]);

  return (
    <div ref={pieces} className={styles.trick} data-over={isOver || undefined}>
      {trick.plays.map(({ seat, piece }) => (
        <div
          key={seat}
          data-place={placeOf(seat, view)}
          data-won={(isOver && seat === trick.winner) || undefined}
          role="img"
          aria-label={`${atStart(name(seat))} played ${say(piece)}`}
        >
          {draw(piece)}
        </div>
      ))}
      {note && <span className={styles.note}>{note}</span>}
    </div>
  );
}
