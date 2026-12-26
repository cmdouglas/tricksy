/** The page could not load. Not for a form's errors, which belong beside the form. */
export function Problem({ onRetry }: { onRetry: () => unknown }) {
  return (
    <div role="alert" className="panel">
      <h1>Cannot reach the server</h1>
      <p>Check your connection, then try again.</p>
      <button type="button" onClick={() => onRetry()}>
        Try again
      </button>
    </div>
  );
}
