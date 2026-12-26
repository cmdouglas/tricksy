import { Link } from "react-router";
import { PageTitle } from "../live/turns";

export function NotFoundPage() {
  return (
    <div className="panel">
      <PageTitle text="Not found" />
      <h1>There is no page here</h1>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
