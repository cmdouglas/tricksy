/** Tiles in a game, with the count and the trumps highlighted for a player who wants that. */

import { createContext, type ReactNode, useContext } from "react";
import type { HouseRules } from "../api";
import { Domino } from "../components/Domino";
import { type Setting, setting } from "../setting";
import styles from "./Tile.module.css";

const COUNT = setting("tricksy.highlight-count", true);
const TRUMPS = setting("tricksy.highlight-trumps", true);

/** What the API numbers a trump of doubles, after the seven suits of pips. */
const DOUBLES = 7;

const endsOf = (domino: string) => domino.split("-").map(Number) as [number, number];

/** Whether a tile is worth points to whoever takes it: its pips come to five or ten. */
export function isCount(domino: string): boolean {
  const [a, b] = endsOf(domino);
  return a + b === 5 || a + b === 10;
}

/** For showing only. What can be played is still for the server to say. */
export function isTrump(
  domino: string,
  trump: number | null,
  rules: Pick<HouseRules, "doubles_are_own_suit">,
): boolean {
  const [a, b] = endsOf(domino);
  if (a === b && (trump === DOUBLES || rules.doubles_are_own_suit)) return trump === DOUBLES;
  return a === trump || b === trump;
}

/** Says which tiles are trumps in the hand that the tiles inside it belong to. */
export const Trumps = createContext<(domino: string) => boolean>(() => false);

/** A tile as the API writes it, "6-4", or turned round, "4-6". */
export function Tile({ domino }: { domino: string }) {
  const [top, bottom] = endsOf(domino);
  const isATrump = useContext(Trumps)(domino);
  const [showCount, showTrumps] = [COUNT.use(), TRUMPS.use()];
  return (
    <Domino
      top={top}
      bottom={bottom}
      isCount={showCount && isCount(domino)}
      isTrump={showTrumps && isATrump}
    />
  );
}

/** Each switch shows what it does, so together they are also the key to the colours. */
export function HighlightSwitches() {
  return (
    // biome-ignore lint/a11y/useSemanticElements: a fieldset is for a form
    <div role="group" aria-label="Highlight" className={styles.switches}>
      <span aria-hidden="true">Highlight</span>
      <Switch of={COUNT} label="Count">
        <Domino top={3} bottom={2} isCount={COUNT.use()} className={styles.sample} />
      </Switch>
      <Switch of={TRUMPS} label="Trumps">
        <Domino top={3} bottom={2} isTrump={TRUMPS.use()} className={styles.sample} />
      </Switch>
    </div>
  );
}

/** Its children show what it is for. */
export function Switch({
  of,
  label,
  children,
}: {
  of: Setting;
  label: string;
  children: ReactNode;
}) {
  const on = of.use();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      className={`quiet ${styles.switch}`}
      onClick={() => of.set(!on)}
    >
      {children}
      {label}
      <span aria-hidden="true" className={styles.state}>
        {on ? "on" : "off"}
      </span>
    </button>
  );
}
