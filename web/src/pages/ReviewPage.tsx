import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { ApiError } from "../api";
import { Problem } from "../components/Problem";
import { gameQuery, reviewQuery } from "../game/queries";
import { Review } from "../game/Review";
import { PageTitle } from "../live/turns";

export function ReviewPage() {
  const { id = "" } = useParams();
  const game = useQuery(gameQuery(id));
  const review = useQuery(reviewQuery(id));
  const refused = [game, review].find(({ error }) => error);
  return (
    <>
      <PageTitle text={`Review of ${id}`} />
      {game.data && review.data ? (
        <Review key={id} game={game.data} hands={review.data} />
      ) : refused?.error instanceof ApiError && refused.error.status < 500 ? (
        <div className="panel">
          <h1>Nothing to review</h1>
          <p>Only a finished game can be reviewed, by the people who played in it.</p>
          <p>
            <Link to="/">Go to your games</Link>
          </p>
        </div>
      ) : (
        refused && <Problem onRetry={refused.refetch} />
      )}
    </>
  );
}
