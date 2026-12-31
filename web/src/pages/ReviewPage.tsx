import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { ApiError } from "../api";
import { Problem } from "../components/Problem";
import { NotShown } from "../game/NotShown";
import { reviewQuery } from "../game/queries";
import { kindNamed } from "../games";
import { PageTitle } from "../live/turns";
import { meQuery } from "../session";

export function ReviewPage() {
  const { id = "" } = useParams();
  const review = useQuery(reviewQuery(id));
  const me = useQuery(meQuery).data;
  const kind = review.data && kindNamed(review.data.kind);
  if (review.data && !kind) return <NotShown game={review.data} />;
  return (
    <>
      <PageTitle text={`Review of ${id}`} />
      {review.data && kind ? (
        <kind.Review key={id} game={review.data} playerId={me?.player_id} />
      ) : review.error instanceof ApiError && review.error.status < 500 ? (
        <div className="panel">
          <h1>Nothing to review</h1>
          <p>
            {review.error.code === "REVIEW_PRIVATE"
              ? "This game is private, so only the people who played in it can review it."
              : review.error.status === 404
                ? `There is no game with the code ${id}. Check it with whoever sent it.`
                : "A game can be reviewed once it is finished."}
          </p>
          <p>
            <Link to="/">Go to your games</Link>
          </p>
        </div>
      ) : (
        review.isError && <Problem onRetry={review.refetch} />
      )}
    </>
  );
}
