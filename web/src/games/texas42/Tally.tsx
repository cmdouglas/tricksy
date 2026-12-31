/** Marks as they are kept on paper: each is one stroke of the word ALL, which is seven. */

import { Switch } from "../../game/Switch";
import { setting } from "../../setting";
import styles from "./Tally.module.css";

const TALLY = setting("tricksy.tally", true);

/** In the order they are written. */
const STROKES = [
  "M10.5 3 2.5 27",
  "M10.5 3 18.5 27",
  "M5.5 18.5H15.5",
  "M25 3V27",
  "M25 27H36",
  "M42 3V27",
  "M42 27H53",
];
const WORD = 56;
const EXTRA = 7;
/** More exclamation points than this would push everything else aside, so they are counted instead. */
const MOST_EXTRA = 7;

/** The strokes still to come are drawn faintly, as far as `goal`. */
function Strokes({ count, goal }: { count: number; goal: number }) {
  const extra = Math.max(0, count - STROKES.length);
  const drawn = extra > MOST_EXTRA ? 1 : extra;
  const width = WORD + drawn * EXTRA;
  return (
    <>
      <svg className={styles.tally} viewBox={`0 0 ${width} 30`} aria-hidden="true">
        {STROKES.map((path, i) => (
          <g key={path} data-written={i < count || undefined}>
            {i < goal && <path className={styles.faint} d={path} />}
            <path className={styles.stroke} d={path} pathLength={1} />
          </g>
        ))}
        {Array.from({ length: drawn }, (_, i) => WORD + (i + 0.5) * EXTRA).map((x) => (
          <path key={x} d={`M${x} 3V19M${x} 26.9V27`} />
        ))}
      </svg>
      {extra > drawn && <span aria-hidden="true">{`\u00d7${extra}`}</span>}
    </>
  );
}

/** A side's marks: as strokes, or as a number for a player who would rather have that. */
export function Tally({ count, goal }: { count: number; goal: number }) {
  if (!TALLY.use()) return count;
  return (
    <span className={styles.marks}>
      <span className="visually-hidden">{count}</span>
      <Strokes count={count} goal={goal} />
    </span>
  );
}

export function TallySwitch() {
  return (
    <Switch of={TALLY} label="Marks as ALL">
      <Strokes count={3} goal={7} />
    </Switch>
  );
}
