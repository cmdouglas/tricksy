import { type ReactNode, useRef, useState } from "react";
import { Link } from "react-router";
import { api, type BySide } from "../../api";
import { Felt, type FeltProps, type ShownTrick } from "../../game/Felt";
import type { Aim } from "../../game/Hand";
import { useChange } from "../../game/queries";
import { Tricks } from "../../game/Tricks";
import { atStart, explainRefusal, namer, otherSide, sideOf } from "../../game/words";
import styles from "./Table.module.css";
import { Tally, TallySwitch } from "./Tally";
import { HighlightSwitches, isTrump, Tile, Trumps } from "./Tile";
import { Turn } from "./Turn";
import type { FinishedHand, Game, Move, Trick, View } from "./types";
import {
  bidName,
  contractName,
  marks,
  resultOf,
  suitName,
  trumpName,
  unnamedContract,
} from "./words";

/** A game in play, or just over, as the player in `view.seat` sees it. */
export function Table({ game, view }: { game: Game; view: View }) {
  const id = game.game_id;
  const move = useChange(id, (input: { version: number; move: Move }) =>
    api.move(id, input.version, input.move),
  );
  const middle = useRef<HTMLDivElement>(null);
  const [aim, setAim] = useState<Aim>(null);
  const name = namer(game, view.seat);
  const version = game.version ?? 0;
  const trumpsWhen = (trump: number | null) => (domino: string) =>
    isTrump(domino, trump, game.house_rules);

  return (
    <Trumps value={trumpsWhen(view.trump)}>
      <div className={styles.page}>
        <h1 className="visually-hidden">Game {id}</h1>
        <Score game={game} view={view} name={name} />
        {view.phase === "GAME_OVER" ? (
          <GameOver view={view} />
        ) : (
          <HandOnFelt game={game} view={view} name={name} middle={middle} aim={aim} />
        )}
        {view.last_hand && (view.phase === "BIDDING" || view.phase === "GAME_OVER") && (
          <Trumps value={trumpsWhen(view.last_hand.trump)}>
            <LastHand hand={view.last_hand} mySeat={view.seat} name={name} />
          </Trumps>
        )}
        {move.error && (
          <p role="alert" className={styles.refusal}>
            {explainRefusal(move.error)}
          </p>
        )}
        {view.phase !== "GAME_OVER" && (
          <Turn
            key={id}
            game={id}
            version={version}
            view={view}
            name={name}
            busy={move.isPending}
            middle={middle}
            onAim={setAim}
            onMove={(chosen) =>
              move.mutateAsync({ version, move: chosen }).then(
                () => true,
                () => false,
              )
            }
          />
        )}
        <Switches />
        {view.completed_tricks.length > 0 && (
          <details className={styles.tricks}>
            <summary>Tricks so far</summary>
            <Tricks tricks={view.completed_tricks.map(shownTrick)} name={name} draw={drawTile} />
          </details>
        )}
      </div>
    </Trumps>
  );
}

/** How this player likes a game to look. */
export function Switches() {
  return (
    <div className={styles.switches}>
      <HighlightSwitches />
      <TallySwitch />
    </div>
  );
}

type Named = { name: (seat: number) => string };

/** The state of the hand and the game, for the side in `view.seat` first. */
export function Score({
  game,
  view,
  name,
  side: sideName = (side) => (side === sideOf(view.seat) ? "Us" : "Them"),
}: {
  game: Pick<Game, "house_rules">;
  view: View;
  side?: (side: keyof BySide) => ReactNode;
} & Named) {
  const us = sideOf(view.seat);
  const them = otherSide(us);
  const tricks = (side: string) =>
    view.completed_tricks.filter((t) => t.winner !== null && sideOf(t.winner) === side).length;
  const points = (side: string) =>
    view.completed_tricks
      .filter((t) => t.winner !== null && sideOf(t.winner) === side)
      .reduce((sum, t) => sum + (t.points ?? 0), 0);
  const playing = view.phase === "PLAYING";
  const needed = playing ? view.points_needed : null;
  const special = view.high_bid && unnamedContract(view.high_bid, view.contract);
  return (
    <div className={styles.score}>
      <table>
        <thead>
          <tr>
            <td />
            <th scope="col">Marks</th>
            {playing && <th scope="col">Tricks</th>}
            {needed && <th scope="col">Points</th>}
          </tr>
        </thead>
        <tbody>
          {([us, them] as const).map((side) => (
            <tr key={side}>
              <th scope="row">{sideName(side)}</th>
              <td>
                <Tally count={view.marks[side]} goal={game.house_rules.marks_to_win} />
              </td>
              {playing && <td>{tricks(side)}</td>}
              {needed && (
                <td>
                  {points(side)}
                  <span className={styles.needed}>/{needed[side]}</span>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <div className={styles.contract}>
        {view.declarer !== null && view.high_bid ? (
          <>
            <span>
              {atStart(name(view.declarer))} bid <strong>{bidName(view.high_bid)}</strong>
            </span>
            {special && (
              <span>
                Playing <strong>{special}</strong>
              </span>
            )}
            {playing && (view.trump !== null || !special) && (
              <span>
                {view.trump === null ? "No trump" : "Trump: "}
                {view.trump !== null && <strong>{trumpName(view.trump)}</strong>}
              </span>
            )}
          </>
        ) : (
          <span>First to {marks(game.house_rules.marks_to_win)}</span>
        )}
      </div>
    </div>
  );
}

const drawTile = (domino: string) => <Tile domino={domino} />;

export const shownTrick = ({ plays, winner }: Trick): ShownTrick => ({
  plays: plays.map(({ seat, domino }) => ({ seat, piece: domino })),
  winner,
});

interface HandOnFeltProps extends Omit<FeltProps, "view" | "trick" | "isOver" | "draw" | "note"> {
  view: View;
}

/** The felt with this hand's bids, or its trick, on it. */
export function HandOnFelt({ under, ...props }: HandOnFeltProps) {
  const { view, name } = props;
  const current = view.current_trick?.plays.length ? view.current_trick : null;
  // Until somebody leads, leave the last trick where everybody can see it.
  const trick = view.phase === "PLAYING" ? (current ?? view.completed_tricks.at(-1)) : undefined;
  return (
    <Felt
      {...props}
      trick={trick && shownTrick(trick)}
      isOver={!current}
      draw={drawTile}
      note={trick && trick.declared_suit !== null && `led as ${suitName(trick.declared_suit)}`}
      under={(seat) => (
        <>
          {view.phase === "BIDDING" && <SeatBid view={view} seat={seat} />}
          {under?.(seat)}
        </>
      )}
    >
      {view.phase !== "PLAYING" && view.high_bid && (
        <p className={styles.highBid}>
          <span>{view.phase === "BIDDING" ? "High bid" : "Winning bid"}</span>
          <strong>{bidName(view.high_bid)}</strong>
          <span>{name(view.high_bid.seat)}</span>
        </p>
      )}
    </Felt>
  );
}

function SeatBid({ view, seat }: { view: View; seat: number }) {
  const bid = view.bids.findLast((b) => b.seat === seat);
  const refused = view.declined_bids.findLast((b) => b.seat === seat);
  if (view.pending_bid?.seat === seat)
    return <span className={styles.bid}>{bidName(view.pending_bid)}?</span>;
  if (bid) return <span className={styles.bid}>{bidName(bid)}</span>;
  if (refused?.contract)
    return <span className={styles.bid}>{contractName(refused.contract)} refused</span>;
  return null;
}

function LastHand({ hand, mySeat, name }: { hand: FinishedHand; mySeat: number } & Named) {
  const takes = (side: keyof BySide) =>
    side === sideOf(mySeat) ? "Your side takes" : "The other side takes";
  return (
    <details className={styles.tricks}>
      <summary>Last hand: {resultOf(hand, name, takes)}</summary>
      <Tricks tricks={hand.completed_tricks.map(shownTrick)} name={name} draw={drawTile} />
    </details>
  );
}

function GameOver({ view }: { view: View }) {
  const us = sideOf(view.seat);
  const [ours, theirs] = [view.marks[us], view.marks[otherSide(us)]];
  return (
    <div className={`panel ${styles.over}`}>
      <h2>{ours > theirs ? "You won" : "You lost"}</h2>
      <p>
        {marks(ours)} to {theirs}.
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
