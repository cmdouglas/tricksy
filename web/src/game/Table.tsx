import { type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import {
  api,
  type FinishedHand,
  type Game,
  type Marks,
  type Move,
  type Trick,
  type View,
} from "../api";
import { animate } from "./animate";
import type { Aim } from "./Hand";
import { useChange } from "./queries";
import styles from "./Table.module.css";
import { Tally, TallySwitch } from "./Tally";
import { HighlightSwitches, isTrump, Tile, Trumps } from "./Tile";
import { Turn } from "./Turn";
import {
  atStart,
  bidName,
  contractName,
  explainRefusal,
  marks,
  namer,
  otherSide,
  resultOf,
  sideOf,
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
          <Felt game={game} view={view} name={name} middle={middle} aim={aim} />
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
            <Tricks tricks={view.completed_tricks} name={name} />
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
  side?: (side: keyof Marks) => ReactNode;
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

const PLACES = ["bottom", "left", "top", "right"] as const;

/** Play passes to the left, so each seat after the player's own is one place further round. */
const placeOf = (seat: number, view: View) => PLACES[(seat - view.seat + 4) % 4] ?? "bottom";

interface FeltProps extends Named {
  game: Pick<Game, "seats">;
  view: View;
  middle?: RefObject<HTMLDivElement | null>;
  aim?: Aim;
  /** Leaves a finished trick where it is, and does not have its winner gather it in. */
  stays?: boolean;
  /** Something to show with a seat. */
  under?: (seat: number) => ReactNode;
}

export function Felt({ game, view, name, middle, aim, stays = false, under }: FeltProps) {
  const current = view.current_trick?.plays.length ? view.current_trick : null;
  // Until somebody leads, leave the last trick where everybody can see it.
  const trick = current ?? view.completed_tricks.at(-1);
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
          {view.phase === "BIDDING" && <SeatBid view={view} seat={seat} />}
          {under?.(seat)}
        </div>
      ))}
      <div ref={middle} className={styles.middle} data-aim={aim ?? undefined}>
        {trick && view.phase === "PLAYING" && (
          <TrickOnTable
            key={trick.plays[0]?.domino}
            trick={trick}
            over={!current}
            stays={stays}
            view={view}
            name={name}
          />
        )}
        {view.phase !== "PLAYING" && view.high_bid && (
          <p className={styles.highBid}>
            <span>{view.phase === "BIDDING" ? "High bid" : "Winning bid"}</span>
            <strong>{bidName(view.high_bid)}</strong>
            <span>{name(view.high_bid.seat)}</span>
          </p>
        )}
      </div>
    </div>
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

/** How long, in milliseconds, a tile takes to land, as in the CSS, and then a finished trick is left. */
const LANDING = 180;
const LOOK = 300;

function middleOf(element: Element) {
  const { x, y, width, height } = element.getBoundingClientRect();
  return { x: x + width / 2, y: y + height / 2 };
}

function TrickOnTable({
  trick,
  over,
  stays,
  view,
  name,
}: { trick: Trick; over: boolean; stays: boolean; view: View } & Named) {
  const tiles = useRef<HTMLDivElement>(null);
  const winner = over && !stays && trick.winner !== null ? placeOf(trick.winner, view) : null;

  // Once everybody has seen the last tile, whoever took the trick gathers it in.
  useEffect(() => {
    if (!winner) return;
    const seat = tiles.current
      ?.closest(`.${styles.felt}`)
      ?.querySelector(`.${styles.seat}[data-place="${winner}"]`);
    if (!tiles.current || !seat) return;
    const [from, to] = [middleOf(tiles.current), middleOf(seat)];
    const gathering = animate(
      tiles.current,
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
    <div ref={tiles} className={styles.trick} data-over={over || undefined}>
      {trick.plays.map(({ seat, domino }) => (
        <div
          key={seat}
          data-place={placeOf(seat, view)}
          data-won={(over && seat === trick.winner) || undefined}
          role="img"
          aria-label={`${atStart(name(seat))} played ${domino}`}
        >
          <Tile domino={domino} />
        </div>
      ))}
      {trick.declared_suit !== null && (
        <span className={styles.led}>led as {suitName(trick.declared_suit)}</span>
      )}
    </div>
  );
}

function Tricks({ tricks, name }: { tricks: Trick[] } & Named) {
  return (
    <ol className={styles.trickList}>
      {tricks.map((trick) => (
        <li key={trick.plays[0]?.domino}>
          <span className={styles.row}>
            {trick.plays.map(({ seat, domino }) => (
              <span
                key={domino}
                role="img"
                aria-label={`${name(seat)} ${domino}`}
                data-won={seat === trick.winner || undefined}
              >
                <Tile domino={domino} />
              </span>
            ))}
          </span>
          {trick.winner !== null && <span>{atStart(name(trick.winner))}</span>}
        </li>
      ))}
    </ol>
  );
}

function LastHand({ hand, mySeat, name }: { hand: FinishedHand; mySeat: number } & Named) {
  const takes = (side: keyof Marks) =>
    side === sideOf(mySeat) ? "Your side takes" : "The other side takes";
  return (
    <details className={styles.tricks}>
      <summary>Last hand: {resultOf(hand, name, takes)}</summary>
      <Tricks tricks={hand.completed_tricks} name={name} />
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
