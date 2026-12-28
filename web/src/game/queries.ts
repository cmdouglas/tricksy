import {
  keepPreviousData,
  type QueryClient,
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { api, type Game, type Which } from "../api";

export const gameKey = (id: string) => ["game", id] as const;

export const gamesKey = ["games"] as const;

export const gamesQuery = queryOptions({ queryKey: gamesKey, queryFn: api.myGames });

/** Under `gamesKey`, so that whatever makes that out of date does the same to this. */
export const pageOfGamesQuery = (which: Which, page: number, size: number) =>
  queryOptions({
    queryKey: [...gamesKey, which, page, size],
    queryFn: () => api.pageOfGames(which, page, size),
    placeholderData: keepPreviousData,
  });

export const gameQuery = (id: string) =>
  queryOptions({
    queryKey: gameKey(id),
    queryFn: () => api.game(id),
  });

/** Brings "my games" up to date, and in the same request the game with this id, which is on show. */
export async function fetchUpdates(client: QueryClient, id: string) {
  const known = client.getQueryData<Game>(gameKey(id));
  let changed: Game | null = null;
  await client.fetchQuery({
    queryKey: gamesKey,
    queryFn: async () => {
      const updates = await api.updates(id, known?.version ?? null);
      changed = updates.changed;
      return updates.games;
    },
  });
  // Not reached if `useChange` has put a stop to it in the meantime.
  if (changed) client.setQueryData(gameKey(id), changed);
}

export const invitationsKey = ["invitations"] as const;

export const invitationsQuery = queryOptions({
  queryKey: invitationsKey,
  queryFn: api.invitations,
});

export const invitedQuery = (id: string) =>
  queryOptions({ queryKey: ["invited", id], queryFn: () => api.invited(id) });

/** It is over, so this never changes. */
export const reviewQuery = (id: string) =>
  queryOptions({
    queryKey: ["review", id],
    queryFn: () => api.review(id),
    staleTime: Number.POSITIVE_INFINITY,
  });

/** Anything that changes a game: `act` returns the game as it then is. */
export function useChange<Input>(id: string, act: (input: Input) => Promise<Game>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: act,
    // An answer already on its way would show the game as it was before this.
    onMutate: () =>
      Promise.all([
        client.cancelQueries({ queryKey: gameKey(id) }),
        client.cancelQueries({ queryKey: gamesKey, exact: true }),
      ]),
    onSuccess: (game) => {
      client.setQueryData(gameKey(id), game);
      client.invalidateQueries({ queryKey: gamesKey });
    },
    // Most refusals mean that the game is no longer as this page shows it.
    onError: () => client.invalidateQueries({ queryKey: gameKey(id) }),
  });
}
