import {
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import { animate } from "./animate";
import { type Turned, useArrangement } from "./arrangement";
import styles from "./Hand.module.css";
import { capital } from "./words";

/** How far a pointer moves, in pixels, before a press becomes a drag. */
const SLIP = 5;
/** The longest gap, in milliseconds, between the two presses of a double-click. */
const DOUBLE = 400;

interface Point {
  x: number;
  y: number;
}

interface Drag {
  /** The hand as it was laid out when the drag began. If that changes, the drag is off. */
  hand: string;
  from: number;
  to: number;
  /** How far the tile has been carried. */
  by: Point;
  /** Where each place in the hand is. */
  places: Point[];
  isOverMiddle: boolean;
  /** Let go there, and staying there until the server has answered. */
  isPlayed: boolean;
}

/** Whether a tile that can be played is being dragged, and whether letting go now would play it. */
export type Aim = "ready" | "over" | null;

export interface HandProps {
  /** Tells this hand from those in the player's other games. */
  game: string;
  hand: readonly string[];
  /** What one of the pieces in it is called: "tile". */
  noun: string;
  draw: (piece: string) => ReactNode;
  /** Names a piece for a screen reader, if not by the name that the server has for it. */
  say?: ((piece: string) => string) | undefined;
  /** If a piece can be turned round. */
  turned?: Turned | undefined;
  /** A "fan" is for many cards: they overlap, and take two rows where there is little room. */
  layout?: "row" | "fan" | undefined;
  playable: ReadonlySet<string>;
  picked: string | undefined;
  busy: boolean;
  onPick: (piece: string) => void;
  /** The middle of the table, where a tile can be dropped to play it. */
  middle: RefObject<HTMLElement | null>;
  onAim: (aim: Aim) => void;
  /** Plays a tile and says whether that was accepted, or returns null if there is more to ask first. */
  onDrop: (piece: string) => Promise<boolean> | null;
}

interface FaceDownProps extends Pick<HandProps, "noun" | "layout"> {
  count: number;
  /** The back of one. */
  back: ReactNode;
}

/** A hand that its own player may not see yet, laid out as it will be when they can. */
export function FaceDown({ count, noun, layout = "row", back }: FaceDownProps) {
  return (
    <div
      role="img"
      aria-label={`${count} ${noun}s, face down`}
      className={styles.hand}
      data-layout={layout}
      data-many={count > 7 || undefined}
      style={{ "--held": count } as CSSProperties}
    >
      {Array.from({ length: count }, (_, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: nothing tells one from another
        <span key={index} className={styles.piece} data-face-down>
          {back}
        </span>
      ))}
    </div>
  );
}

/**
 * The player's tiles, or cards: "piece" is either. Pressing one picks it, if it can be played, and
 * dragging it to the middle of the table plays it. At any time they can be dragged into another
 * order, and tiles turned round with a double-click.
 */
export function Hand(props: HandProps) {
  const { game, hand, noun, draw, say, turned, layout = "row", playable, picked, busy } = props;
  const { onPick, middle, onAim, onDrop } = props;
  const [shown, save] = useArrangement(game, hand, turned);
  const [drag, setDrag] = useState<Drag | null>(null);
  const row = useRef<HTMLDivElement>(null);
  const pressed = useRef<Point | null>(null);
  const wasDragged = useRef(false);
  const lastPress = useRef({ piece: "", at: 0 });

  const order = shown.join(" ");
  const live = drag?.hand === order ? drag : null;
  /** The server's name for a piece, whichever way round the player has it. */
  const nameOf = (piece: string) => (hand.includes(piece) || !turned ? piece : turned(piece));
  const tileAt = (index: number) => row.current?.children[index] as HTMLElement | undefined;

  const canPlay = (piece: string) => !busy && playable.has(piece);
  const dragged = live && !live.isPlayed ? nameOf(shown[live.from] as string) : null;
  const aim = dragged === null || !canPlay(dragged) ? null : live?.isOverMiddle ? "over" : "ready";
  useEffect(() => {
    onAim(aim);
    return () => onAim(null);
  }, [aim, onAim]);

  function move(from: number, to: number) {
    const rest = shown.filter((_, index) => index !== from);
    // Now, not in a moment: the caller goes on to use the tile where it has landed.
    flushSync(() => {
      setDrag(null);
      save([...rest.slice(0, to), shown[from] as string, ...rest.slice(to)]);
    });
  }

  function turn(index: number) {
    if (!turned) return;
    save(shown.map((piece, i) => (i === index ? turned(piece) : piece)));
    // Half a turn is just what swapping the ends looks like, so it can start from there.
    animate(tileAt(index)?.firstElementChild, { rotate: ["180deg", "360deg"] });
  }

  function onPointerDown(event: PointerEvent) {
    wasDragged.current = false;
    const canStart = event.isPrimary && event.button === 0 && !live?.isPlayed;
    pressed.current = canStart ? at(event) : null;
  }

  function onPointerMove(event: PointerEvent, index: number) {
    if (!pressed.current) return;
    const now = at(event);
    const by = { x: now.x - pressed.current.x, y: now.y - pressed.current.y };
    if (!live) {
      if (wasDragged.current || Math.hypot(by.x, by.y) < SLIP) return;
      wasDragged.current = true;
      event.currentTarget.setPointerCapture(event.pointerId);
    }
    const places = live?.places ?? shown.map((_, i) => placeOf(tileAt(i)));
    const from = live?.from ?? index;
    const isOverMiddle = isInside(middle.current, event);
    const to = isOverMiddle ? from : nearest(places, from, by);
    setDrag({ hand: order, from, to, by, places, isOverMiddle, isPlayed: false });
  }

  function onPointerUp() {
    if (!pressed.current) return;
    pressed.current = null;
    if (!live || dragged === null) return;
    const answer = aim === "over" ? onDrop(dragged) : null;
    if (!answer) return land(live);
    setDrag({ ...live, isPlayed: true });
    // Once it is accepted the tile is no longer in the hand, so there is nothing to put back.
    void answer.then((isAccepted) => isAccepted || land(live));
  }

  function land({ from, to, by, places }: Drag) {
    const gap = between(places, to, from);
    move(from, to);
    // It was let go near its new place. Slide it the rest of the way.
    animate(tileAt(to), { translate: [`${gap.x + by.x}px ${gap.y + by.y}px`, "0px 0px"] });
  }

  function onPointerCancel() {
    pressed.current = null;
    setDrag(null);
  }

  function onClick(event: MouseEvent, index: number, piece: string) {
    if (wasDragged.current) return;
    if (canPlay(piece)) onPick(piece);
    // Counted here because not every phone reports a double-click. A key press has no `detail`.
    const last = lastPress.current;
    const isDouble = event.detail > 0 && last.piece === piece && event.timeStamp - last.at < DOUBLE;
    lastPress.current = { piece: isDouble ? "" : piece, at: event.timeStamp };
    if (isDouble) turn(index);
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>, index: number) {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key.toLowerCase() === "f") return turn(index);
    const to = index + (event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0);
    if (!event.shiftKey || to === index || to < 0 || to >= shown.length) return;
    event.preventDefault();
    const tile = event.currentTarget;
    move(index, to);
    // Moving a tile in the page can lose it the focus.
    tile.focus();
  }

  return (
    <>
      {/* biome-ignore lint/a11y/useSemanticElements: a fieldset is for a form */}
      <div
        ref={row}
        role="group"
        aria-label={`${capital(noun)}s`}
        aria-describedby="arranging"
        className={styles.hand}
        data-layout={layout}
        // More than fit in one row of a phone with room to press each.
        data-many={shown.length > 7 || undefined}
        style={{ "--held": shown.length } as CSSProperties}
        data-dragging={live !== null || undefined}
      >
        {shown.map((held, index) => {
          const piece = nameOf(held);
          const { x, y } = live ? shift(live, index) : { x: 0, y: 0 };
          return (
            <button
              key={piece}
              type="button"
              className={styles.piece}
              style={live ? { translate: `${x}px ${y}px` } : undefined}
              aria-label={say?.(piece) ?? piece}
              aria-pressed={piece === picked}
              aria-disabled={!canPlay(piece)}
              data-unplayable={(playable.size > 0 && !playable.has(piece)) || undefined}
              data-dragged={live?.from === index || undefined}
              onPointerDown={onPointerDown}
              onPointerMove={(event) => onPointerMove(event, index)}
              onPointerUp={onPointerUp}
              onPointerCancel={onPointerCancel}
              onClick={(event) => onClick(event, index, piece)}
              onKeyDown={(event) => onKeyDown(event, index)}
            >
              {draw(held)}
            </button>
          );
        })}
      </div>
      <p id="arranging" className="visually-hidden">
        Shift and an arrow key moves a {noun}.{turned && " F turns it round."}
      </p>
    </>
  );
}

const at = (event: PointerEvent): Point => ({ x: event.pageX, y: event.pageY });

function isInside(element: Element | null, { clientX, clientY }: PointerEvent): boolean {
  if (!element) return false;
  const { left, right, top, bottom } = element.getBoundingClientRect();
  return clientX >= left && clientX <= right && clientY >= top && clientY <= bottom;
}

/** These ignore any shift, so they say where a tile belongs even while it is somewhere else. */
const placeOf = (tile: HTMLElement | undefined): Point => ({
  x: tile?.offsetLeft ?? 0,
  y: tile?.offsetTop ?? 0,
});

/** The way from one place to another. */
function between(places: Point[], from: number, to: number): Point {
  const [a, b] = [places[from], places[to]];
  return a && b ? { x: b.x - a.x, y: b.y - a.y } : { x: 0, y: 0 };
}

/** The place nearest to a tile carried `by` this much from its own. */
function nearest(places: Point[], from: number, by: Point): number {
  const far = places.map((_, to) => {
    const way = between(places, from, to);
    return Math.hypot(way.x - by.x, way.y - by.y);
  });
  return far.indexOf(Math.min(...far));
}

/** How far a tile is from its own place during a drag: carried, or making room. */
function shift({ from, to, by, places }: Drag, index: number): Point {
  if (index === from) return by;
  if (index > from && index <= to) return between(places, index, index - 1);
  if (index < from && index >= to) return between(places, index, index + 1);
  return { x: 0, y: 0 };
}
