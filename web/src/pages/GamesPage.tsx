import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, type PageOfGames, type Which } from "../api";
import { Problem } from "../components/Problem";
import { GameGroups } from "../game/GameGroups";
import { invitationsKey, invitationsQuery, pageOfGamesQuery } from "../game/queries";
import { capital } from "../game/words";
import { labelOf } from "../games";
import { usePolling } from "../live/polling";
import { PageTitle } from "../live/turns";
import { meQuery } from "../session";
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
          <Invitations />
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

  function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code"));
    navigate(`/games/${encodeURIComponent(code.trim().toUpperCase())}`);
  }

  return (
    <div className={styles.start}>
      <Link to="/games/new" className="button">
        New table
      </Link>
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
      <Link to="/rules">House rules</Link>
    </div>
  );
}

/** Tables that the player has been asked to join. The rest of the page does not wait for them. */
function Invitations() {
  const me = useQuery(meQuery).data;
  const client = useQueryClient();
  const invitations = useQuery(invitationsQuery).data;
  usePolling(invitationsKey, () => 10_000);
  const decline = useMutation({
    mutationFn: (id: string) => api.removeInvite(id, me?.player_id ?? ""),
    onSettled: () => client.invalidateQueries({ queryKey: invitationsKey }),
  });
  if (!invitations?.length) return null;
  return (
    <section>
      <h2>Invitations</h2>
      <ul className={styles.invitations}>
        {invitations.map(({ game_id, kind, invited_by, seats, seat_count }) => (
          <li key={game_id}>
            <span>
              <strong>{invited_by}</strong> has invited you to{" "}
              {labelOf(kind) && `${labelOf(kind)} at `}
              <span className="code">{game_id}</span>
              <small>
                {seat_count - seats.length === 1
                  ? "1 seat left"
                  : `${seat_count - seats.length} seats left`}
              </small>
            </span>
            <span className={styles.answers}>
              <Link to={`/games/${game_id}`} className="button">
                Choose a seat
              </Link>
              <button
                type="button"
                className={styles.decline}
                disabled={decline.isPending}
                onClick={() => decline.mutate(game_id)}
              >
                Decline
              </button>
            </span>
          </li>
        ))}
      </ul>
      {decline.isError && <p role="alert">Could not decline. Try again in a moment.</p>}
    </section>
  );
}
