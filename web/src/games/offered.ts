/**
 * Spades is not finished, so it is offered only to somebody who asks for it, with `?spades=on` in the
 * address of any page (DESIGN.md §15.3). This browser then remembers, until `?spades=off`. It hides
 * the offer and not the game: a link or an invitation to a table of spades works either way.
 *
 * To offer it to everybody, have `useOffered` return every game, and delete the rest.
 */

import { useLayoutEffect } from "react";
import { useLocation } from "react-router";
import { setting } from "../setting";
import { DEFAULT_KIND, KIND_NAMES } from ".";

const SPADES = setting("tricksy.spades", false);

/** The games that this player can start a table of, by `kind`. The first is the usual one. */
export function useOffered(): string[] {
  return SPADES.use() ? KIND_NAMES : [DEFAULT_KIND];
}

/** Does as the address asks. */
export function useOfferSwitch() {
  const asked = new URLSearchParams(useLocation().search).get("spades");
  useLayoutEffect(() => {
    if (asked === "on" || asked === "off") SPADES.set(asked === "on");
  }, [asked]);
}
