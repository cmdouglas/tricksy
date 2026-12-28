import { Fragment, type ReactNode, useEffect, useEffectEvent } from "react";
import { Link, useSearchParams } from "react-router";
import type { GameReview, Marks, ReviewedHand, View } from "../api";
import { DominoBack } from "../components/Domino";
import styles from "./Review.module.css";
import { Felt, Score } from "./Table";
import { HighlightSwitches, isTrump, Tile, Trumps } from "./Tile";
import { bidName, namer, resultOf, sideOf } from "./words";

/**
 * A finished game, a trick at a time, from any seat. The address says what is being looked at, so it
 * can be reloaded or sent to somebody else.
 */
export function Review({ game, playerId }: { game: GameReview; playerId: string | undefined }) {
  const { hands } = game;
  const [search, setSearch] = useSearchParams();
  const asked = (key: string, most: number) =>
    Math.min(Math.max(0, Math.trunc(Number(search.get(key))) || 0), most);
  /** Nobody's, for somebody who did not play. */
  const mine = game.seats.find((each) => each.player_id === playerId)?.seat;
  const seat = search.has("seat") ? asked("seat", game.seat_count - 1) : (mine ?? 0);
  const index = Math.max(1, asked("hand", hands.length)) - 1;
  const hand = hands[index] as ReviewedHand;
  const last = hand.completed_tricks.length;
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
      : before && (() => show({ hand: index, trick: before.completed_tricks.length }));
  const next =
    trick < last
      ? () => show({ trick: trick + 1 })
      : index + 1 < hands.length
        ? () => toHand(index + 1)
        : undefined;
  useArrowKeys(previous, next);

  // Everybody by name: "you" and "us" would be confusing from somebody else's seat.
  const name = namer(game, -1);
  const playersOn = (side: keyof Marks) =>
    game.seats.filter((each) => sideOf(each.seat) === side).map((each) => each.username);
  const view = viewAt(hand, trick, seat);
  const tiles = (of: number, isShown: boolean) => (
    <Tiles hand={hand} trick={trick} seat={of} isShown={isShown} name={name(of)} />
  );

  return (
    <Trumps value={(domino) => isTrump(domino, hand.trump, game.house_rules)}>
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
                  Hand {i + 1} of {hands.length}: {name(each.declarer)} bid {bidName(each.high_bid)}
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
        <Score
          game={game}
          view={{ ...view, phase: "PLAYING" }}
          name={name}
          side={(side) =>
            playersOn(side).map((player, i) => (
              <Fragment key={player}>
                {i > 0 && " & "}
                <span className={styles.sideName}>{player}</span>
              </Fragment>
            ))
          }
        />
        <Felt
          game={game}
          view={view}
          name={name}
          stays
          under={(of) => of !== seat && tiles(of, isOpen)}
        />
        <div className={styles.own}>{tiles(seat, true)}</div>
        <p className={styles.story}>
          {storyOf(hand, trick, name)}
          {trick === last &&
            ` ${resultOf(hand, name, (side) => `${playersOn(side).join(" & ")} take`)}`}
        </p>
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
        <HighlightSwitches />
      </div>
    </Trumps>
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

/** What a seat held when a trick began, with the tile they then played standing out. */
function Tiles({
  hand,
  trick,
  seat,
  isShown,
  name,
}: {
  hand: ReviewedHand;
  trick: number;
  seat: number;
  isShown: boolean;
  name: string;
}) {
  const played = hand.completed_tricks
    .slice(0, trick)
    .map((each) => each.plays.find((play) => play.seat === seat)?.domino);
  const now = trick > 0 ? played.pop() : undefined;
  const held = (hand.hands[seat] ?? []).filter((domino) => !played.includes(domino));
  if (!isShown)
    return (
      <div className={styles.tiles} role="img" aria-label={`${name}'s tiles, face down`}>
        {held
          .filter((domino) => domino !== now)
          .map((domino) => (
            <span key={domino}>
              <DominoBack />
            </span>
          ))}
      </div>
    );
  return (
    <ul className={styles.tiles} aria-label={`${name}'s tiles`}>
      {held.map((domino) => (
        <li key={domino} data-played={domino === now || undefined}>
          <span className="visually-hidden">
            {domino}
            {domino === now && ", played"}
          </span>
          <Tile domino={domino} />
        </li>
      ))}
    </ul>
  );
}

function storyOf(hand: ReviewedHand, trick: number, name: (seat: number) => string): string {
  const { plays, winner, points } = hand.completed_tricks[trick - 1] ?? {};
  const lead = plays?.[0];
  if (!lead || winner == null) return `${name(hand.dealer)} dealt.`;
  const worth = hand.points_needed
    ? `, worth ${points === 1 ? "1 point" : `${points} points`}`
    : "";
  const took = lead.seat === winner ? "took" : `${name(winner)} took`;
  return `${name(lead.seat)} led and ${took} the trick${worth}.`;
}

/** The hand once `trick` tricks had been played, as the table draws it. */
function viewAt(hand: ReviewedHand, trick: number, seat: number): View {
  const { marks, marks_won: won } = hand;
  const isOver = trick === hand.completed_tricks.length;
  return {
    phase: trick === 0 ? "BIDDING" : "PLAYING",
    seat,
    dealer: hand.dealer,
    to_act: null,
    marks: isOver
      ? {
          north_south: marks.north_south + won.north_south,
          east_west: marks.east_west + won.east_west,
        }
      : marks,
    bids: hand.bids,
    high_bid: hand.high_bid,
    pending_bid: null,
    declined_bids: hand.declined_bids,
    declarer: hand.declarer,
    contract: hand.contract,
    points_needed: hand.points_needed,
    trump: hand.trump,
    hand: null,
    current_trick: null,
    completed_tricks: hand.completed_tricks.slice(0, trick),
    last_hand: null,
    legal_moves: [],
  };
}
