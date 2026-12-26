import { useEffect, useReducer } from "react";
import type { Game } from "../api";
import { stepsBetween } from "./steps";

/** How long each move stays before the next, in milliseconds. A whole trick takes longer to see. */
const MOVE = 800;
const TRICK = 1_300;

interface Playback {
  shown: Game;
  /** Still to be shown. The last is the game as it is. */
  next: Game[];
  /** Whether what is shown must have its time before anything else is, even if nothing waits yet. */
  held: boolean;
}

/** A trick has just been taken, and is on its way to whoever took it. */
const isTrickOver = ({ view }: Game) =>
  view?.phase === "PLAYING" &&
  !view.current_trick?.plays.length &&
  view.completed_tricks.length > 0;

const showing = (shown: Game, next: Game[]): Playback => ({
  shown,
  next,
  held: isTrickOver(shown),
});

type Event = { type: "arrived"; game: Game } | { type: "advance" } | { type: "skip" };

function reduce(state: Playback, event: Event): Playback {
  const latest = state.next.at(-1) ?? state.shown;
  switch (event.type) {
    case "skip":
      return { shown: latest, next: [], held: false };
    case "advance": {
      const [shown, ...next] = state.next;
      return shown ? showing(shown, next) : { ...state, held: false };
    }
    case "arrived": {
      const { game } = event;
      if (!latest.view || !game.view) return { shown: game, next: [], held: false };
      if ((game.version ?? 0) <= (latest.version ?? 0)) return state;
      const steps = stepsBetween(latest.view, game.view).map((view) => ({ ...game, view }));
      const [first, ...rest] = steps;
      return state.held || state.next.length || !first
        ? { ...state, next: [...state.next, ...steps] }
        : showing(first, rest);
    }
  }
}

/** `game` as the player should see it now: moves made since they last saw it appear one by one. */
export function usePlayback(game: Game): Game {
  const [{ shown, next, held }, dispatch] = useReducer(reduce, {
    shown: game,
    next: [],
    held: false,
  });

  const waiting = next.length > 0;

  useEffect(() => {
    dispatch({ type: "arrived", game });
    // Nobody is watching, and whoever comes back wants to see where things stand.
    if (document.hidden) dispatch({ type: "skip" });
  }, [game]);

  useEffect(() => {
    if (!waiting && !held) return;
    const timer = setTimeout(
      () => dispatch({ type: "advance" }),
      isTrickOver(shown) ? TRICK : MOVE,
    );
    return () => clearTimeout(timer);
    // Not `next` itself: another move joining the queue must not start this one's time again.
  }, [shown, waiting, held]);

  useEffect(() => {
    const skip = () => dispatch({ type: "skip" });
    document.addEventListener("visibilitychange", skip);
    return () => document.removeEventListener("visibilitychange", skip);
  }, []);

  return shown;
}
