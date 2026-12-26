import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { Layout } from "./components/Layout";
import { Problem } from "./components/Problem";
import { AuthPage } from "./pages/AuthPage";
import { GamePage } from "./pages/GamePage";
import { GamesPage } from "./pages/GamesPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { meQuery } from "./session";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route element={<SignedOutOnly />}>
          <Route path="sign-in" element={<AuthPage key="sign-in" kind="signIn" />} />
          <Route path="register" element={<AuthPage key="register" kind="register" />} />
        </Route>
        <Route element={<SignedInOnly />}>
          <Route index element={<GamesPage />} />
          <Route path="games/:id" element={<GamePage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

/** Sends anybody else to sign in, and remembers where they were going. */
function SignedInOnly() {
  const me = useQuery(meQuery);
  const { pathname } = useLocation();
  if (me.data) return <Outlet />;
  if (me.data === null) return <Navigate to="/sign-in" replace state={{ from: pathname }} />;
  return me.isError ? <Problem onRetry={me.refetch} /> : null;
}

/** Signing in ends here too: once it has worked, this moves them on. */
function SignedOutOnly() {
  const me = useQuery(meQuery);
  const { state } = useLocation();
  if (me.data) return <Navigate to={state?.from ?? "/"} replace />;
  if (me.data === null) return <Outlet />;
  return me.isError ? <Problem onRetry={me.refetch} /> : null;
}
