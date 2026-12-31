import { queryOptions } from "@tanstack/react-query";
import { api } from "../api";
import { kindNamed } from "../games";

export const ruleSetsKey = ["rule-sets"] as const;

/** Those that everybody has, then the player's own, of the games that this site can show. */
export const ruleSetsQuery = queryOptions({
  queryKey: ruleSetsKey,
  queryFn: async () => (await api.ruleSets()).filter((set) => kindNamed(set.kind)),
});

export const ruleChoicesQuery = queryOptions({
  queryKey: ["rule-choices"],
  queryFn: api.ruleChoices,
  staleTime: Number.POSITIVE_INFINITY,
});
