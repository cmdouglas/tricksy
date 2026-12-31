import { useQuery } from "@tanstack/react-query";
import { Link, Outlet } from "react-router";
import { DingSwitch } from "../live/DingSwitch";
import { TurnWatcher } from "../live/turns";
import { meQuery, useSignOut } from "../session";
import { Domino } from "./Domino";
import styles from "./Layout.module.css";

export function Layout() {
  const me = useQuery(meQuery);
  const signOut = useSignOut();
  return (
    <>
      <header className={styles.header}>
        <Link to="/" className={styles.name}>
          <Domino top={4} bottom={2} className={styles.logo} />
          <span>The&nbsp;Tricks Parlor</span>
        </Link>
        {me.data && (
          <div className={styles.player}>
            {signOut.isError && <span role="alert">Could not sign out.</span>}
            <TurnWatcher />
            <Link to="/account" className={styles.username} title="Your email">
              {me.data.username}
            </Link>
            <DingSwitch className={styles.ding} />
            <button
              type="button"
              className="quiet"
              disabled={signOut.isPending}
              onClick={() => signOut.mutate()}
            >
              Sign out
            </button>
          </div>
        )}
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </>
  );
}
