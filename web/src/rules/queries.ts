import { queryOptions } from "@tanstack/react-query";
import { api } from "../api";

export const ruleSetsKey = ["rule-sets"] as const;

/** Those that everybody has, then the player's own. */
export const ruleSetsQuery = queryOptions({ queryKey: ruleSetsKey, queryFn: api.ruleSets });

export const ruleChoicesQuery = queryOptions({
  queryKey: ["rule-choices"],
  queryFn: api.ruleChoices,
  staleTime: Number.POSITIVE_INFINITY,
});
