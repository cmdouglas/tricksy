import { useQuery } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useMatch } from "react-router";
import type { Game, GameSummary } from "../api";
import { gamesKey, gamesQuery } from "../game/queries";
import { dingFor, wakeOnFirstPress } from "./ding";
import { usePolling } from "./polling";
import { useTick } from "./ticker";

/** `legal_moves` is empty while earlier moves are still being shown. */
export const isMyTurn = ({ view }: Game) =>
  view !== null && view.to_act === view.seat && view.legal_moves.length > 0;

/** Dings when it becomes the player's turn, but not if it was already when the page opened. */
export function useDingOnTurn(gameId: string, mine: boolean | undefined, version: number | null) {
  const before = useRef(mine);
  const ding = useEffectEvent(() => void dingFor(gameId, version));
  useEffect(() => {
    if (mine && before.current === false) ding();
    before.current = mine;
  }, [mine]);
}

/** Keeps "my games" fresh on every page, and dings for the games that are not on it. */
export function TurnWatcher() {
  const open = useMatch("/games/:id")?.params.id;
  const games = useQuery(gamesQuery).data;
  usePolling(gamesKey, () => 10_000);
  useEffect(wakeOnFirstPress, []);

  const before = useRef<GameSummary[] | undefined>(undefined);
  const dingForNew = useEffectEvent((now: GameSummary[]) => {
    for (const game of now) {
      const was = before.current?.find((g) => g.game_id === game.game_id);
      // The page of an open game dings for itself, once it has shown the moves that led there.
      if (game.is_my_turn && was?.is_my_turn === false && game.game_id !== open)
        void dingFor(game.game_id, game.version);
    }
  });
  useEffect(() => {
    if (!games) return;
    dingForNew(games);
    before.current = games;
  }, [games]);
  return null;
}

/**
 * The tab's title, taking turns with "Your turn" while any game waits for the player. A page showing a
 * game says so itself, in `game`, since it knows sooner than the list does.
 */
export function PageTitle({ text, game }: { text: string; game?: { id: string; mine: boolean } }) {
  const games = useQuery({ ...gamesQuery, enabled: false }).data;
  const waiting = game?.mine || games?.some((g) => g.is_my_turn && g.game_id !== game?.id) || false;
  const [flash, setFlash] = useState(false);
  useTick(() => setFlash((on) => !on), waiting);
  return <title>{waiting && flash ? "● Your turn" : `${text} - Tricksy`}</title>;
}
