import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type Game } from "../api";

export const gameKey = (id: string) => ["game", id] as const;

export const gamesKey = ["games"] as const;

export const gamesQuery = queryOptions({ queryKey: gamesKey, queryFn: api.myGames });

export const gameQuery = (id: string) =>
  queryOptions({
    queryKey: gameKey(id),
    queryFn: () => api.game(id),
  });

/** Anything that changes a game: `act` returns the game as it then is. */
export function useChange<Input>(id: string, act: (input: Input) => Promise<Game>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: act,
    // An answer already on its way would show the game as it was before this.
    onMutate: () => client.cancelQueries({ queryKey: gameKey(id) }),
    onSuccess: (game) => {
      client.setQueryData(gameKey(id), game);
      client.invalidateQueries({ queryKey: gamesKey });
    },
    // Most refusals mean that the game is no longer as this page shows it.
    onError: () => client.invalidateQueries({ queryKey: gameKey(id) }),
  });
}
