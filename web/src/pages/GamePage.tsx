import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useParams } from "react-router";
import { ApiError, type Game } from "../api";
import { Problem } from "../components/Problem";
import { Announcement } from "../game/Announcement";
import { Lobby } from "../game/Lobby";
import { usePlayback } from "../game/playback";
import { gameKey, gameQuery, reviewQuery } from "../game/queries";
import { Table } from "../game/Table";
import { usePolling } from "../live/polling";
import { isMyTurn, PageTitle, useDingOnTurn } from "../live/turns";

export function GamePage() {
  const { id = "" } = useParams();
  const game = useQuery(gameQuery(id));
  usePolling(gameKey(id), useMaxAge(game.data), game.data?.status !== "COMPLETE");
  return game.data ? (
    <OpenGame key={id} game={game.data} />
  ) : (
    <>
      <PageTitle text={id} />
      {game.error && <NoGame id={id} error={game.error} onRetry={game.refetch} />}
    </>
  );
}

function OpenGame({ game }: { game: Game }) {
  const { shown, news, onSaid } = usePlayback(game);
  const id = shown.game_id;
  const mine = isMyTurn(shown);
  useDingOnTurn(id, mine, shown.version);
  return (
    <>
      <PageTitle text={id} game={{ id, mine }} />
      {shown.view ? <Table game={shown} view={shown.view} /> : <Lobby game={shown} />}
      {news && <Announcement key={news.title} news={news} onDone={onSaid} />}
    </>
  );
}

/** Often while things are happening, less so once they have not for a while. */
function useMaxAge(game: Game | undefined) {
  const [seen, setSeen] = useState({ game, at: Date.now() });
  // The query keeps the same object for as long as the answer is the same.
  if (seen.game !== game) setSeen({ game, at: Date.now() });
  return () => (Date.now() - seen.at < 2 * 60_000 ? 2_000 : 10_000);
}

function NoGame({ id, error, onRetry }: { id: string; error: Error; onRetry: () => unknown }) {
  const status = error instanceof ApiError ? error.status : 0;
  // Somebody else's game can still be looked back through once it is over.
  const review = useQuery({ ...reviewQuery(id), enabled: status === 403 });
  if (review.data) return <Navigate to={`/games/${id}/review`} replace />;
  if (review.isLoading) return null;
  if (status !== 404 && status !== 403) return <Problem onRetry={onRetry} />;
  return (
    <div className="panel">
      <h1>{status === 404 ? "No such table" : "Not your table"}</h1>
      <p>
        {status === 404
          ? `There is no table with the code ${id}. Check it with whoever sent it.`
          : `The game at ${id} is private, by invitation only, or under way without you.`}
      </p>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
