/** The games that this site can show, by `kind` (DESIGN.md §15.2). The server may have others. */

import type { Kind } from "./kind";
import * as texas42 from "./texas42";

const KINDS: ReadonlyMap<string, Kind> = new Map([["texas42", texas42]]);

export const kindNamed = (kind: string) => KINDS.get(kind);
