import { useEffect, useReducer } from "react";
import type { Game } from "../api";
import type { Kind } from "../games/kind";
import type { News } from "./news";

/** How long each move stays before the next, in milliseconds. A whole trick takes longer to see. */
const MOVE = 800;
const TRICK = 1_300;

interface Playback {
  shown: Game;
  /** Still to be shown. The last is the game as it is. */
  next: Game[];
  /** How long what is shown must have before anything else is, even if nothing waits yet. */
  held: number;
  /** Something to say about how the game came to be as it is shown, until it has been said. */
  news: News | null;
}

/** A trick has just been taken, and is on its way to whoever took it. */
const isTrickOver = ({ view }: Game) =>
  view?.phase === "PLAYING" &&
  !view.current_trick?.plays.length &&
  view.completed_tricks.length > 0;

const newsOf = (kind: Kind, before: Game, after: Game) =>
  before.view && after.view ? kind.newsBetween(before.view, after.view, after) : null;

function showing(kind: Kind, before: Game, shown: Game, next: Game[]): Playback {
  const news = newsOf(kind, before, shown);
  // Whoever is to act can do so at once, and see it happen.
  const isWatching = shown.view?.to_act !== shown.view?.seat;
  const held = isTrickOver(shown) ? TRICK : news && isWatching ? news.lasts : 0;
  return { shown, next, held, news };
}

type Event =
  | { type: "arrived"; game: Game }
  | { type: "advance"; from: Game }
  | { type: "skip" }
  | { type: "said" };

function reduce(kind: Kind, state: Playback, event: Event): Playback {
  const latest = state.next.at(-1) ?? state.shown;
  switch (event.type) {
    case "skip":
      return {
        shown: latest,
        next: [],
        held: 0,
        // Of all that was missed, only how the game ended is worth saying late.
        news:
          [newsOf(kind, state.shown, latest), state.news].find((news) => news?.isResult) ?? null,
      };
    case "said":
      return { ...state, news: null };
    case "advance": {
      if (state.shown !== event.from) return state;
      const [shown, ...next] = state.next;
      return shown ? showing(kind, state.shown, shown, next) : { ...state, held: 0 };
    }
    case "arrived": {
      const { game } = event;
      if (!latest.view || !game.view) return { shown: game, next: [], held: 0, news: null };
      if ((game.version ?? 0) <= (latest.version ?? 0)) return state;
      const steps = kind
        .stepsBetween(latest.view, game.view, game)
        .map((view) => ({ ...game, view }));
      const [first, ...rest] = steps;
      return state.held || state.next.length || !first
        ? { ...state, next: [...state.next, ...steps] }
        : showing(kind, state.shown, first, rest);
    }
  }
}

/**
 * `game` as the player should see it now: moves made since they last saw it appear one by one, and
 * wait for any news to be said.
 */
export function usePlayback(game: Game, kind: Kind) {
  const [{ shown, next, held, news }, dispatch] = useReducer(
    (state: Playback, event: Event) => reduce(kind, state, event),
    { shown: game, next: [], held: 0, news: null },
  );

  const waiting = next.length > 0;

  useEffect(() => {
    dispatch({ type: "arrived", game });
    // Nobody is watching, and whoever comes back wants to see where things stand.
    if (document.hidden) dispatch({ type: "skip" });
  }, [game]);

  useEffect(() => {
    if (!waiting && !held) return;
    const timer = setTimeout(() => dispatch({ type: "advance", from: shown }), held || MOVE);
    return () => clearTimeout(timer);
    // Not `next` itself: another move joining the queue must not start this one's time again.
  }, [shown, waiting, held]);

  useEffect(() => {
    const skip = () => dispatch({ type: "skip" });
    document.addEventListener("visibilitychange", skip);
    return () => document.removeEventListener("visibilitychange", skip);
  }, []);

  return { shown, news, onSaid: () => dispatch({ type: "said" }) };
}
