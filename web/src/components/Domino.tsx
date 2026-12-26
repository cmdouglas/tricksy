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
  className = "",
}: {
  top: number;
  bottom: number;
  className?: string | undefined;
}) {
  return (
    <svg viewBox="0 0 50 100" className={`${styles.domino} ${className}`} aria-hidden="true">
      <rect x="1" y="1" width="48" height="98" rx="8" className={styles.face} />
      <path d="M8 50h34" className={styles.divider} />
      <Half pips={top} y={0} />
      <Half pips={bottom} y={50} />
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

/** A tile as the API writes it, "6-4". */
export function Tile({ domino }: { domino: string }) {
  const [top, bottom] = domino.split("-").map(Number);
  return <Domino top={top ?? 0} bottom={bottom ?? 0} />;
}
