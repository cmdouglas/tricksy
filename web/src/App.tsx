import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { Layout } from "./components/Layout";
import { Problem } from "./components/Problem";
import { useOfferSwitch } from "./games/offered";
import { AccountPage } from "./pages/AccountPage";
import { AuthPage } from "./pages/AuthPage";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { GamePage } from "./pages/GamePage";
import { AllGamesPage, GamesPage } from "./pages/GamesPage";
import { NewGamePage } from "./pages/NewGamePage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ReviewPage } from "./pages/ReviewPage";
import { RuleSetPage } from "./pages/RuleSetPage";
import { RulesPage } from "./pages/RulesPage";
import { ResetPasswordPage, VerifyEmailPage } from "./pages/TokenPages";
import { meQuery } from "./session";

export function App() {
  useOfferSwitch();
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route element={<SignedOutOnly />}>
          <Route path="sign-in" element={<AuthPage key="sign-in" kind="signIn" />} />
          <Route path="register" element={<AuthPage key="register" kind="register" />} />
        </Route>
        <Route element={<SignedInOnly />}>
          <Route index element={<GamesPage />} />
          <Route path="my-games/active" element={<AllGamesPage key="active" which="active" />} />
          <Route
            path="my-games/finished"
            element={<AllGamesPage key="finished" which="finished" />}
          />
          <Route path="games/new" element={<NewGamePage />} />
          <Route path="games/:id" element={<GamePage />} />
          <Route path="games/:id/review" element={<ReviewPage />} />
          <Route path="rules" element={<RulesPage />} />
          <Route path="rules/new" element={<RuleSetPage />} />
          <Route path="rules/:id" element={<RuleSetPage />} />
          <Route path="account" element={<AccountPage />} />
        </Route>
        {/* An email can be opened anywhere, signed in or not. */}
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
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
