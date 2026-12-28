import { type CSSProperties, useEffect, useEffectEvent, useSyncExternalStore } from "react";
import styles from "./Announcement.module.css";
import type { News } from "./news";

/**
 * News across the whole screen for a moment. It stops nobody from playing, and is hidden from screen
 * readers, since everything it says is on the page as well.
 */
export function Announcement({ news, onDone }: { news: News; onDone: () => void }) {
  // Somebody who is away should not miss how the game ended.
  const isSeen = useSyncExternalStore(onVisibility, () => !document.hidden);
  const done = useEffectEvent(onDone);
  const { title, detail, tone, isResult, lasts } = news;
  useEffect(() => {
    if (!isSeen) return;
    const timer = setTimeout(() => done(), lasts);
    return () => clearTimeout(timer);
  }, [isSeen, lasts]);

  if (!isSeen) return null;
  return (
    <div
      className={styles.announcement}
      aria-hidden="true"
      data-news={title}
      data-tone={tone}
      data-result={isResult || undefined}
      style={{ "--lasts": `${lasts}ms` } as CSSProperties}
    >
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  );
}

function onVisibility(changed: () => void) {
  document.addEventListener("visibilitychange", changed);
  return () => document.removeEventListener("visibilitychange", changed);
}
