import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <div className="panel">
      <title>Not found - Tricksy</title>
      <h1>There is no page here</h1>
      <p>
        <Link to="/">Go to your games</Link>
      </p>
    </div>
  );
}
