import { useEffect, useReducer } from "react";
import type { Game } from "../api";
import { stepsBetween } from "./steps";

/** How long each move stays before the next, in milliseconds. A whole trick takes longer to see. */
const MOVE = 800;
const TRICK = 1_600;

interface Playback {
  shown: Game;
  /** Still to be shown. The last is the game as it is. */
  next: Game[];
}

type Event = { type: "arrived"; game: Game } | { type: "advance" } | { type: "skip" };

function reduce(state: Playback, event: Event): Playback {
  const latest = state.next.at(-1) ?? state.shown;
  switch (event.type) {
    case "skip":
      return state.next.length ? { shown: latest, next: [] } : state;
    case "advance": {
      const [shown, ...next] = state.next;
      return shown ? { shown, next } : state;
    }
    case "arrived": {
      const { game } = event;
      if (!latest.view || !game.view) return { shown: game, next: [] };
      if ((game.version ?? 0) <= (latest.version ?? 0)) return state;
      const steps = stepsBetween(latest.view, game.view).map((view) => ({ ...game, view }));
      const [first, ...rest] = steps;
      return state.next.length || !first
        ? { ...state, next: [...state.next, ...steps] }
        : { shown: first, next: rest };
    }
  }
}

/** `game` as the player should see it now: moves made since they last saw it appear one by one. */
export function usePlayback(game: Game): Game {
  const [{ shown, next }, dispatch] = useReducer(reduce, { shown: game, next: [] });

  useEffect(() => {
    dispatch({ type: "arrived", game });
    // Nobody is watching, and whoever comes back wants to see where things stand.
    if (document.hidden) dispatch({ type: "skip" });
  }, [game]);

  useEffect(() => {
    if (next.length === 0) return;
    const trickOver = shown.view?.phase === "PLAYING" && !shown.view.current_trick?.plays.length;
    const timer = setTimeout(
      () => dispatch({ type: "advance" }),
      trickOver && shown.view?.completed_tricks.length ? TRICK : MOVE,
    );
    return () => clearTimeout(timer);
  }, [shown, next]);

  useEffect(() => {
    const skip = () => dispatch({ type: "skip" });
    document.addEventListener("visibilitychange", skip);
    return () => document.removeEventListener("visibilitychange", skip);
  }, []);

  return shown;
}
