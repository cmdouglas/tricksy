import { type QueryKey, useQueryClient } from "@tanstack/react-query";
import { useTick } from "./ticker";

/**
 * Fetches a query again, or does `refetch` instead, whenever it is older than `maxAge`, in a hidden tab too. React Query's own
 * `refetchInterval` runs on the page's timers, which are not enough there.
 */
export function usePolling(queryKey: QueryKey, maxAge: () => number, refetch?: () => unknown) {
  const client = useQueryClient();
  useTick(() => {
    const state = client.getQueryState(queryKey);
    // A fetch that is waiting for the page to be looked at before it retries is "paused".
    if (!state || state.fetchStatus === "fetching") return;
    // Nothing to keep fresh. The page is showing the error, and offers to try again.
    if (state.data === undefined) return;
    // A little less, or a tick that comes a moment early would put it off for a whole second.
    if (Date.now() - Math.max(state.dataUpdatedAt, state.errorUpdatedAt) >= maxAge() - 200)
      void (refetch ? refetch() : client.refetchQueries({ queryKey, exact: true }));
  });
}
