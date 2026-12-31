import type { ReactNode } from "react";
import type { Setting } from "../setting";
import styles from "./Switch.module.css";

/** Turns a setting on or off. Its children show what it is for. */
export function Switch({
  of,
  label,
  children,
}: {
  of: Setting;
  label: string;
  children: ReactNode;
}) {
  const on = of.use();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      className={`quiet ${styles.switch}`}
      onClick={() => of.set(!on)}
    >
      {children}
      {label}
      <span aria-hidden="true" className={styles.state}>
        {on ? "on" : "off"}
      </span>
    </button>
  );
}
