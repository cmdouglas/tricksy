import { Link } from "react-router";
import type { Game } from "../api";
import { PageTitle } from "../live/turns";

/** In place of a game that this site cannot show, which would look broken if it tried. */
export function NotShown({ game }: { game: Pick<Game, "game_id" | "kind"> }) {
  return (
    <div className="panel">
      <PageTitle text={game.game_id} />
      <h1>Not here yet</h1>
      <p>
        <span className="code">{game.game_id}</span> is a game of {game.kind}, which this site
        cannot show yet.
      </p>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
