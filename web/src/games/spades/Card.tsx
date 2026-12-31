import styles from "./Card.module.css";
import type { Suit } from "./cards";

/** Each in a square of 24, and told apart by shape alone. */
const SHAPES: Record<Suit, string> = {
  S: "M12 1C10 5.5 2.5 9 2.5 14.5c0 3.2 2.3 5 4.8 5 1.6 0 2.9-.7 3.7-1.9-.2 2.2-1 4-2.6 5.4h7.2c-1.6-1.4-2.4-3.2-2.6-5.4.8 1.2 2.1 1.9 3.7 1.9 2.5 0 4.8-1.8 4.8-5C21.5 9 14 5.5 12 1Z",
  H: "M12 22.5C10 18 1.8 14 1.8 7.7 1.8 4.2 4.3 2 7.1 2 9.3 2 11.2 3.3 12 5.5 12.8 3.3 14.7 2 16.9 2c2.8 0 5.3 2.2 5.3 5.7C22.2 14 14 18 12 22.5Z",
  C: "M12 1.5a5 5 0 0 0-4.4 7.3A5 5 0 1 0 11 17.1c-.1 2.4-.9 4.3-2.6 5.9h7.2c-1.7-1.6-2.5-3.5-2.6-5.9a5 5 0 1 0 3.4-8.3A5 5 0 0 0 12 1.5Z",
  D: "M12 1 20.5 12 12 23 3.5 12Z",
};

const STAR = "M12 1.5 15.1 8.6 22.8 9.4 17 14.5 18.7 22.1 12 18.1 5.3 22.1 7 14.5 1.2 9.4 8.9 8.6Z";

interface Props {
  /** As the API writes it: "QS", "TH", "BJ". */
  card: string;
  /** With no more than its rank and suit, large, for where there is little room. */
  isSmall?: boolean;
  /** Marks a card that plays as a spade although another suit is printed on it. */
  isWild?: boolean;
}

/** A card face up. A picture only: name it in the text around it. */
export function Card({ card, isSmall = false, isWild = false }: Props) {
  const isJoker = card === "BJ" || card === "LJ";
  const suit = isJoker ? "S" : (card.charAt(1) as Suit);
  const rank = card.charAt(0) === "T" ? "10" : card.charAt(0);
  return (
    <svg
      viewBox="0 0 50 70"
      className={styles.card}
      data-red={suit === "H" || suit === "D" || undefined}
      data-joker={isJoker ? card : undefined}
      data-small={isSmall || undefined}
      aria-hidden="true"
    >
      <rect x="0.75" y="0.75" width="48.5" height="68.5" rx="5" className={styles.face} />
      {isJoker ? (
        <Joker isBig={card === "BJ"} isSmall={isSmall} />
      ) : isSmall ? (
        <>
          <text
            x="25"
            y="32"
            textAnchor="middle"
            className={styles.rank}
            data-wide={rank === "10" || undefined}
          >
            {rank}
          </text>
          <Shape of={SHAPES[suit]} x={12} y={38} size={26} />
        </>
      ) : (
        <>
          <text
            x="10.5"
            y="18"
            textAnchor="middle"
            className={styles.rank}
            data-wide={rank === "10" || undefined}
          >
            {rank}
          </text>
          <Shape of={SHAPES[suit]} x={4.5} y={21} size={12} />
          <Shape of={SHAPES[suit]} x={18} y={35} size={27} />
        </>
      )}
      {isWild && (
        <g className={styles.wild}>
          <circle cx="41" cy="9" r="7" />
          <Shape of={SHAPES.S} x={36.5} y={4.5} size={9} />
        </g>
      )}
    </svg>
  );
}

/** The big one is solid and the little one an outline, and each says which it is. */
function Joker({ isBig, isSmall }: { isBig: boolean; isSmall: boolean }) {
  const word = isBig ? "BIG" : "LITTLE";
  if (isSmall)
    return (
      <>
        <Shape of={STAR} x={10} y={6} size={30} isOutline={!isBig} />
        <text x="25" y="58" textAnchor="middle" className={styles.word}>
          {isBig ? "BIG" : "LTL"}
        </text>
      </>
    );
  return (
    <>
      <Shape of={STAR} x={3.5} y={4} size={14} isOutline={!isBig} />
      <Shape of={SHAPES.S} x={4.5} y={21} size={12} />
      <Shape of={STAR} x={17} y={27} size={27} isOutline={!isBig} />
      <text x="30" y="64" textAnchor="middle" className={styles.word}>
        {word}
      </text>
    </>
  );
}

/** A card face down. */
export function CardBack() {
  return (
    <svg viewBox="0 0 50 70" className={styles.card} aria-hidden="true">
      <rect x="0.75" y="0.75" width="48.5" height="68.5" rx="5" className={styles.face} />
      <rect x="4.5" y="4.5" width="41" height="61" rx="3" className={styles.back} />
    </svg>
  );
}

function Shape(props: { of: string; x: number; y: number; size: number; isOutline?: boolean }) {
  const { of, x, y, size, isOutline = false } = props;
  return (
    <path
      d={of}
      transform={`translate(${x} ${y}) scale(${size / 24})`}
      className={styles.shape}
      data-outline={isOutline || undefined}
    />
  );
}
