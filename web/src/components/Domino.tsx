import styles from "./Domino.module.css";

/** Which of a half's nine places have a pip, reading across from the top left. */
const PIPS: readonly (readonly number[])[] = [
  [],
  [4],
  [2, 6],
  [2, 4, 6],
  [0, 2, 6, 8],
  [0, 2, 4, 6, 8],
  [0, 2, 3, 5, 6, 8],
];

/** A tile standing on end, `top` over `bottom`. A picture only: name it in the text around it. */
export function Domino({
  top,
  bottom,
  isCount = false,
  isTrump = false,
  className = "",
}: {
  top: number;
  bottom: number;
  /** Highlighted as worth points: larger, green pips. */
  isCount?: boolean;
  /** Highlighted as a trump: a gold face. */
  isTrump?: boolean;
  className?: string | undefined;
}) {
  return (
    <svg
      viewBox="0 0 50 100"
      className={`${styles.domino} ${className}`}
      data-count={isCount || undefined}
      data-trump={isTrump || undefined}
      aria-hidden="true"
    >
      <rect x="1" y="1" width="48" height="98" rx="8" className={styles.face} />
      <path d="M8 50h34" className={styles.divider} />
      <Half pips={top} y={0} />
      <Half pips={bottom} y={50} />
    </svg>
  );
}

/** A tile lying face down. */
export function DominoBack() {
  return (
    <svg viewBox="0 0 50 100" className={styles.domino} aria-hidden="true">
      <rect x="1" y="1" width="48" height="98" rx="8" className={styles.back} />
    </svg>
  );
}

function Half({ pips, y }: { pips: number; y: number }) {
  return PIPS[pips]?.map((place) => (
    <circle
      key={place}
      cx={13 + 12 * (place % 3)}
      cy={y + 13 + 12 * Math.floor(place / 3)}
      r="4.4"
      className={styles.pip}
    />
  ));
}
