import { ApiError } from "./api";

export const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Why the API said no: in this page's words for the codes it `known`s, or else in the API's own. */
export function explain(error: Error, known: Record<string, string>): string {
  if (!(error instanceof ApiError) || error.status >= 500)
    return "Cannot reach the server. Try again in a moment.";
  return known[error.code] ?? `${capital(error.message)}.`;
}
