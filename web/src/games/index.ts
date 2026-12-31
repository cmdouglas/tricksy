/** The games that this site can show, by `kind` (DESIGN.md §15.2). The server may have others. */

import type { Kind } from "./kind";
import * as spades from "./spades";
import * as texas42 from "./texas42";

export const DEFAULT_KIND = "texas42";

const KINDS: ReadonlyMap<string, Kind> = new Map<string, Kind>([
  [DEFAULT_KIND, texas42],
  ["spades", spades],
]);

export const KIND_NAMES = [...KINDS.keys()];

export const kindNamed = (kind: string) => KINDS.get(kind);

/** What to call a game among others. The usual one is not worth a mention. */
export const labelOf = (kind: string) =>
  kind === DEFAULT_KIND ? undefined : (kindNamed(kind)?.name ?? kind);
