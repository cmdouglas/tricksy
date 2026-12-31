import { type ReactNode, type RefObject, useRef, useState } from "react";
import { Link } from "react-router";
import type { Game, Move, View } from "../api";
import type { Aim } from "./Hand";
import { useMoves } from "./moves";
import styles from "./Table.module.css";
import { explainRefusal } from "./words";

/** What a game's own part of the page needs to let its player move. */
export interface TurnProps {
  game: string;
  version: number;
  busy: boolean;
  /** Says whether the move was accepted. */
  onMove: (move: Move) => Promise<boolean>;
  middle: RefObject<HTMLElement | null>;
  onAim: (aim: Aim) => void;
}

interface Props {
  game: Game;
  view: View;
  score: ReactNode;
  felt: (at: { middle: RefObject<HTMLDivElement | null>; aim: Aim }) => ReactNode;
  /** In place of the felt, once the game is over. */
  ending: ReactNode;
  lastHand: ReactNode;
  turn: (props: TurnProps) => ReactNode;
  switches?: ReactNode;
  tricks: ReactNode;
}

/** A game in play, or just over: where everything goes, whichever game it is. */
export function TablePage(props: Props) {
  const { game, view, score, felt, ending, lastHand, turn, switches, tricks } = props;
  const { busy, error, onMove } = useMoves(game);
  const middle = useRef<HTMLDivElement>(null);
  const [aim, setAim] = useState<Aim>(null);
  const isOver = view.phase === "GAME_OVER";
  return (
    <div className={styles.page}>
      <h1 className="visually-hidden">Game {game.game_id}</h1>
      {score}
      {isOver ? ending : felt({ middle, aim })}
      {(view.phase === "BIDDING" || isOver) && lastHand}
      {error && (
        <p role="alert" className={styles.refusal}>
          {explainRefusal(error)}
        </p>
      )}
      {!isOver &&
        turn({
          game: game.game_id,
          version: game.version ?? 0,
          busy,
          onMove,
          middle,
          onAim: setAim,
        })}
      {switches}
      {view.completed_tricks.length > 0 && (
        <details className={styles.tricks}>
          <summary>Tricks so far</summary>
          {tricks}
        </details>
      )}
    </div>
  );
}

export function GameOver({
  ours,
  theirs,
  scoreName,
}: {
  ours: number;
  theirs: number;
  scoreName: (score: number) => string;
}) {
  return (
    <div className={`panel ${styles.over}`}>
      <h2>{ours > theirs ? "You won" : "You lost"}</h2>
      <p>
        {scoreName(ours)} to {theirs}.
      </p>
      <p>
        <Link to="review" className="button">
          Review the game
        </Link>
      </p>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
