import {
  QueryCache,
  QueryClient,
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";
import { ApiError, api, type Credentials, type Player } from "./api";

const isSignedOut = (error: unknown) => error instanceof ApiError && error.status === 401;

/** Who is signed in here, or `null` for nobody. Page scripts cannot see the cookie, so ask. */
export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: async (): Promise<Player | null> => {
    try {
      return await api.me();
    } catch (error) {
      if (isSignedOut(error)) return null;
      throw error;
    }
  },
  staleTime: Number.POSITIVE_INFINITY,
});

export const contactsKey = ["contacts"] as const;

export const contactsQuery = queryOptions({ queryKey: contactsKey, queryFn: api.contacts });

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      // Signed out from somewhere else, such as by a password reset.
      onError: (error) => {
        if (isSignedOut(error)) client.setQueryData(meQuery.queryKey, null);
      },
    }),
    defaultOptions: {
      queries: {
        // The API meant any 4xx it gave. Anything else may pass.
        retry: (failures, error) =>
          failures < 2 && !(error instanceof ApiError && error.status < 500),
      },
    },
  });
  return client;
}

/** Forgets everything fetched for whoever was here before. */
function nowPlaying(client: QueryClient, player: Player | null) {
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== meQuery.queryKey[0] });
  client.setQueryData(meQuery.queryKey, player);
}

export function useSignIn(kind: "register" | "signIn") {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (who: Credentials) => api[kind](who),
    onSuccess: (player) => nowPlaying(client, player),
  });
}

/** For when something other than signing out has signed this browser out. */
export function useSignedOut() {
  const client = useQueryClient();
  return () => nowPlaying(client, null);
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      try {
        await api.signOut();
      } catch (error) {
        if (!isSignedOut(error)) throw error; // already signed out is what was wanted
      }
    },
    onSuccess: () => nowPlaying(client, null),
  });
}
