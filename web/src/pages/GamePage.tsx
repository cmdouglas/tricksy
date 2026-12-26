import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { ApiError } from "../api";
import { Problem } from "../components/Problem";
import { Lobby } from "../game/Lobby";
import { gameQuery } from "../game/queries";
import { Table } from "../game/Table";

export function GamePage() {
  const { id = "" } = useParams();
  const game = useQuery(gameQuery(id));
  return (
    <>
      <title>{`${id} - Tricksy`}</title>
      {game.data?.view ? (
        <Table key={id} game={game.data} view={game.data.view} />
      ) : game.data ? (
        <Lobby key={id} game={game.data} />
      ) : (
        game.error && <NoGame id={id} error={game.error} onRetry={game.refetch} />
      )}
    </>
  );
}

function NoGame({ id, error, onRetry }: { id: string; error: Error; onRetry: () => unknown }) {
  const status = error instanceof ApiError ? error.status : 0;
  if (status !== 404 && status !== 403) return <Problem onRetry={onRetry} />;
  return (
    <div className="panel">
      <h1>{status === 404 ? "No such table" : "Not your table"}</h1>
      <p>
        {status === 404
          ? `There is no table with the code ${id}. Check it with whoever sent it.`
          : `The game at ${id} is under way without you, or is by invitation only.`}
      </p>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
