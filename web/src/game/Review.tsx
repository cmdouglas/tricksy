import { Fragment, type ReactNode, useEffect, useEffectEvent } from "react";
import { Link, useSearchParams } from "react-router";
import type { BySide, GameReview } from "../api";
import type { ShownTrick } from "./Felt";
import styles from "./Review.module.css";
import { namer, sideOf } from "./words";

/** What a hand of any game has once everybody may see it. */
interface AnyHand {
  /** What was dealt to each seat, in order of seat. */
  hands: string[][];
}

/** What is being looked at. */
interface Moment<Hand> {
  hand: Hand;
  /** How many tricks had been played. 0 is the bidding. */
  trick: number;
  /** Whose seat it is seen from. */
  seat: number;
  /** Everybody by name: "you" and "us" would be confusing from somebody else's seat. */
  name: (seat: number) => string;
  playersOn: (side: keyof BySide) => string;
  /** The same, as it goes in a table. */
  sideName: (side: keyof BySide) => ReactNode;
  /** What to show with each of the other seats: what it held. */
  under: (seat: number) => ReactNode;
}

interface Props<Hand extends AnyHand> {
  game: GameReview<Hand>;
  playerId: string | undefined;
  /** What one of the pieces in a hand is called: "tile". */
  noun: string;
  tricksOf: (hand: Hand) => ShownTrick[];
  /** `isSmall` for the other seats. */
  draw: (piece: string, hand: Hand, isSmall: boolean) => ReactNode;
  say?: ((piece: string) => string) | undefined;
  /** A piece face down. */
  back: ReactNode;
  titleOf: (hand: Hand, name: (seat: number) => string) => string;
  score: (moment: Moment<Hand>) => ReactNode;
  felt: (moment: Moment<Hand>) => ReactNode;
  /** What happened in the trick, or before the first. */
  story: (moment: Moment<Hand>) => string;
  switches?: ReactNode;
}

/**
 * A finished game, a trick at a time, from any seat. The address says what is being looked at, so it
 * can be reloaded or sent to somebody else.
 */
export function Review<Hand extends AnyHand>(props: Props<Hand>) {
  const { game, playerId, noun, tricksOf, titleOf } = props;
  const { hands } = game;
  const [search, setSearch] = useSearchParams();
  const asked = (key: string, most: number) =>
    Math.min(Math.max(0, Math.trunc(Number(search.get(key))) || 0), most);
  /** Nobody's, for somebody who did not play. */
  const mine = game.seats.find((each) => each.player_id === playerId)?.seat;
  const seat = search.has("seat") ? asked("seat", game.seat_count - 1) : (mine ?? 0);
  const index = Math.max(1, asked("hand", hands.length)) - 1;
  const hand = hands[index] as Hand;
  const last = tricksOf(hand).length;
  /** 0 is the bidding. */
  const trick = asked("trick", last);
  const isOpen = search.get("open") === "all";

  function show(next: Record<string, string | number>) {
    // Going back should leave the review, not go through it again.
    setSearch({ ...Object.fromEntries(search), ...mapToText(next) }, { replace: true });
  }
  const toHand = (to: number) => show({ hand: to + 1, trick: 0 });
  const before = hands[index - 1];
  const previous =
    trick > 0
      ? () => show({ trick: trick - 1 })
      : before && (() => show({ hand: index, trick: tricksOf(before).length }));
  const next =
    trick < last
      ? () => show({ trick: trick + 1 })
      : index + 1 < hands.length
        ? () => toHand(index + 1)
        : undefined;
  useArrowKeys(previous, next);

  const name = namer(game, -1);
  const playersOn = (side: keyof BySide) =>
    game.seats.filter((each) => sideOf(each.seat) === side).map((each) => each.username);
  const held = (of: number, isShown: boolean) => (
    <Held
      dealt={hand.hands[of] ?? []}
      played={tricksOf(hand)
        .slice(0, trick)
        .map(({ plays }) => plays.find((play) => play.seat === of)?.piece)}
      isShown={isShown}
      label={`${name(of)}'s ${noun}s`}
      draw={(piece) => props.draw(piece, hand, of !== seat)}
      say={props.say}
      back={props.back}
    />
  );
  const moment: Moment<Hand> = {
    hand,
    trick,
    seat,
    name,
    playersOn: (side) => playersOn(side).join(" & "),
    sideName: (side) =>
      playersOn(side).map((player, i) => (
        <Fragment key={player}>
          {i > 0 && " & "}
          <span className={styles.sideName}>{player}</span>
        </Fragment>
      )),
    under: (of) => of !== seat && held(of, isOpen),
  };

  return (
    <div className={styles.page}>
      <div className={styles.top}>
        <h1>
          Review of <span className="code">{game.game_id}</span>
        </h1>
        {mine === undefined ? (
          <Link to="/">Your games</Link>
        ) : (
          <Link to={`/games/${game.game_id}`}>Back to the game</Link>
        )}
      </div>
      <div className={styles.controls}>
        <Pager
          what="hand"
          onPrevious={index > 0 ? () => toHand(index - 1) : undefined}
          onNext={index + 1 < hands.length ? () => toHand(index + 1) : undefined}
        >
          <select
            aria-label="Hand"
            value={index}
            onChange={(event) => toHand(Number(event.target.value))}
          >
            {hands.map((each, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: a hand is known by its number
              <option key={i} value={i}>
                Hand {i + 1} of {hands.length}: {titleOf(each, name)}
              </option>
            ))}
          </select>
        </Pager>
        <Pager what="trick" onPrevious={previous} onNext={next}>
          <output className={styles.step}>
            {trick === 0 ? "Bidding" : `Trick ${trick} of ${last}`}
          </output>
        </Pager>
      </div>
      {props.score(moment)}
      {props.felt(moment)}
      <div className={styles.own}>{held(seat, true)}</div>
      <p className={styles.story}>{props.story(moment)}</p>
      <div className={styles.options}>
        <label>
          Seen by{" "}
          <select value={seat} onChange={(event) => show({ seat: event.target.value })}>
            {game.seats.map((each) => (
              <option key={each.seat} value={each.seat}>
                {each.username}
                {each.seat === mine && " (you)"}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          role="switch"
          aria-checked={isOpen}
          className="quiet"
          onClick={() => show({ open: isOpen ? "" : "all" })}
        >
          Show all hands{" "}
          <span aria-hidden="true" className={styles.state}>
            {isOpen ? "on" : "off"}
          </span>
        </button>
      </div>
      {props.switches}
    </div>
  );
}

const mapToText = (values: Record<string, string | number>) =>
  Object.fromEntries(Object.entries(values).map(([key, value]) => [key, String(value)]));

function useArrowKeys(previous: (() => void) | undefined, next: (() => void) | undefined) {
  const press = useEffectEvent((event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    // An arrow already means something there.
    if (event.target instanceof HTMLSelectElement) return;
    if (event.key === "ArrowLeft") previous?.();
    if (event.key === "ArrowRight") next?.();
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => press(event);
    addEventListener("keydown", listen);
    return () => removeEventListener("keydown", listen);
  }, []);
}

function Pager({
  what,
  onPrevious,
  onNext,
  children,
}: {
  what: string;
  onPrevious: (() => void) | undefined;
  onNext: (() => void) | undefined;
  children: ReactNode;
}) {
  const button = (label: string, arrow: string, act: (() => void) | undefined) => (
    <button
      type="button"
      className="quiet"
      aria-label={`${label} ${what}`}
      disabled={!act}
      onClick={act}
    >
      {arrow}
    </button>
  );
  return (
    <div className={styles.pager}>
      {button("Previous", "\u2190", onPrevious)}
      {children}
      {button("Next", "\u2192", onNext)}
    </div>
  );
}

/** What a seat held when a trick began, with the piece they then played standing out. */
function Held(props: {
  dealt: string[];
  /** To each trick so far, or nothing by somebody who sat it out. */
  played: (string | undefined)[];
  isShown: boolean;
  label: string;
  draw: (piece: string) => ReactNode;
  say: ((piece: string) => string) | undefined;
  back: ReactNode;
}) {
  const { dealt, isShown, label, draw, say = (piece) => piece, back } = props;
  const now = props.played.at(-1);
  const gone = props.played.slice(0, -1);
  const held = dealt.filter((piece) => !gone.includes(piece));
  if (!isShown)
    return (
      <div className={styles.held} role="img" aria-label={`${label}, face down`}>
        {held
          .filter((piece) => piece !== now)
          .map((piece) => (
            <span key={piece}>{back}</span>
          ))}
      </div>
    );
  return (
    <ul className={styles.held} aria-label={label}>
      {held.map((piece) => (
        <li key={piece} data-played={piece === now || undefined}>
          <span className="visually-hidden">
            {say(piece)}
            {piece === now && ", played"}
          </span>
          {draw(piece)}
        </li>
      ))}
    </ul>
  );
}
