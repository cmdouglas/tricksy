import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, type PageOfGames, type Which } from "../api";
import { Problem } from "../components/Problem";
import { GameGroups } from "../game/GameGroups";
import { gameKey, pageOfGamesQuery } from "../game/queries";
import { capital } from "../game/words";
import { usePolling } from "../live/polling";
import { PageTitle } from "../live/turns";
import { ruleSetsKey, ruleSetsQuery } from "../rules/queries";
import styles from "./GamesPage.module.css";

/** How many of each kind of game the front page shows, and a page of all of them. */
const [FEW, MANY] = [10, 20];

export function GamesPage() {
  const active = usePageOfGames("active", 1, FEW);
  const finished = usePageOfGames("finished", 1, FEW);
  const failed = [active, finished].find((games) => games.isError && !games.data);
  return (
    <div className={styles.page}>
      <PageTitle text="Your games" />
      {failed && <Problem onRetry={failed.refetch} />}
      {active.data && finished.data && (
        <>
          <h1>Your games</h1>
          <Start />
          {active.data.total + finished.data.total === 0 && <p>You are not in any games yet.</p>}
          <GameGroups games={active.data.games} />
          <More which="active" shown={active.data} />
          <GameGroups games={finished.data.games} />
          <More which="finished" shown={finished.data} />
        </>
      )}
    </div>
  );
}

function More({ which, shown }: { which: Which; shown: PageOfGames }) {
  if (shown.total <= shown.games.length) return null;
  return (
    <p className={styles.more}>
      <Link to={`/my-games/${which}`}>
        Show all {shown.total} {which} games
      </Link>
    </p>
  );
}

/** Every game of one kind, a page at a time. */
export function AllGamesPage({ which }: { which: Which }) {
  const [search] = useSearchParams();
  const asked = Math.max(1, Math.trunc(Number(search.get("page"))) || 1);
  const games = usePageOfGames(which, asked, MANY);
  const title = `${capital(which)} games`;
  if (!games.data) return games.isError ? <Problem onRetry={games.refetch} /> : null;
  const { page, pages, total } = games.data;
  return (
    <div className={styles.page}>
      <PageTitle text={title} />
      <Link to="/">Your games</Link>
      <h1>{title}</h1>
      {total === 0 && <p>There are none.</p>}
      <GameGroups games={games.data.games} />
      {pages > 1 && (
        <nav className={styles.pages} aria-label="Pages">
          {page > 1 && (
            <Link to={`?page=${page - 1}`} className="button quiet" rel="prev">
              Previous
            </Link>
          )}
          <span aria-current="page">
            Page {page} of {pages}
          </span>
          {page < pages && (
            <Link to={`?page=${page + 1}`} className="button quiet" rel="next">
              Next
            </Link>
          )}
        </nav>
      )}
    </div>
  );
}

function usePageOfGames(which: Which, page: number, size: number) {
  const query = pageOfGamesQuery(which, page, size);
  usePolling(query.queryKey, () => 10_000);
  return useQuery(query);
}

function Start() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const ruleSets = useQuery(ruleSetsQuery).data;
  const create = useMutation({
    // Any seat will do: the others are the same until somebody sits in one.
    mutationFn: (rules: string | undefined) => api.createGame(0, rules),
    onSuccess: (game) => {
      client.setQueryData(gameKey(game.game_id), game);
      navigate(`/games/${game.game_id}`);
    },
    // The rules may have been deleted on another device. Saying what went wrong does not wait for this.
    onError: () => void client.invalidateQueries({ queryKey: ruleSetsKey }),
  });

  function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const rules = new FormData(event.currentTarget).get("rules");
    create.mutate(rules ? String(rules) : undefined);
  }

  function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code"));
    navigate(`/games/${encodeURIComponent(code.trim().toUpperCase())}`);
  }

  return (
    <div className={styles.start}>
      <form onSubmit={start}>
        <select name="rules" aria-label="Rules for the table">
          {/* A table can be started before these arrive, or if they never do. */}
          {ruleSets ? (
            ruleSets.map((set) => (
              <option key={set.rule_set_id} value={set.rule_set_id}>
                {set.prebuilt ? `${set.name} rules` : set.name}
              </option>
            ))
          ) : (
            <option value="">Default rules</option>
          )}
        </select>
        <button type="submit" disabled={create.isPending}>
          Start a table
        </button>
      </form>
      <form onSubmit={open}>
        <input
          name="code"
          aria-label="Table code"
          placeholder="Table code"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          required
        />
        <button type="submit" className="quiet">
          Open
        </button>
      </form>
      <p>
        <Link to="/rules">House rules</Link>
      </p>
      {create.isError && <p role="alert">Could not start a table. Try again in a moment.</p>}
    </div>
  );
}
