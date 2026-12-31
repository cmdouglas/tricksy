import { useState } from "react";
import type { TurnProps } from "../../game/TablePage";
import { Turn as AnyTurn, statusOf } from "../../game/Turn";
import turnStyles from "../../game/Turn.module.css";
import { capital } from "../../game/words";
import { cardName, inOrder } from "./cards";
import { drawCard } from "./Table";
import styles from "./Turn.module.css";
import type { HouseRules, View } from "./types";
import { bidName } from "./words";

interface Props extends TurnProps {
  view: View;
  name: (seat: number) => string;
  rules: HouseRules;
}

export function Turn(props: Props) {
  const { version, view, name, rules } = props;
  return (
    <AnyTurn
      {...props}
      seat={view.seat}
      status={statusOf(view, name, () => "to bid")}
      isMine={view.legal_moves.length > 0}
      hand={inOrder(view.hand ?? [], rules.deck)}
      noun="card"
      draw={drawCard(rules.deck, false)}
      say={cardName}
      layout="fan"
      plays={view.legal_moves.flatMap((move) =>
        move.kind === "PLAY_CARD" ? [{ piece: move.card, move }] : [],
      )}
    >
      <Bidding key={version} {...props} />
    </AnyTurn>
  );
}

function Bidding({ view, busy, onMove }: Props) {
  const bids = view.legal_moves.filter((move) => move.kind === "BID");
  const [picked, setPicked] = useState<(typeof bids)[number] | null>(null);
  if (bids.length === 0) return null;
  const partner = view.bids.find((bid) => bid.seat === (view.seat + 2) % 4);
  return (
    <div className={turnStyles.panel}>
      <fieldset disabled={busy}>
        <legend>How many tricks will you take?</legend>
        <div className={styles.bids}>
          {bids.map((bid) => (
            <button
              key={bid.tricks}
              type="button"
              className={turnStyles.choice}
              aria-pressed={bid === picked}
              onClick={() => setPicked(bid)}
            >
              {capital(bidName(bid))}
            </button>
          ))}
        </div>
      </fieldset>
      <p className={turnStyles.hint}>
        {picked?.tricks === 0
          ? "Nil: 100 points if you take no tricks at all, and 100 lost if you take any."
          : partner
            ? `Your partner bid ${bidName(partner)}.`
            : "Your partner has not bid yet."}
      </p>
      <div className={turnStyles.actions}>
        <button type="button" disabled={busy || !picked} onClick={() => picked && onMove(picked)}>
          Bid {picked && bidName(picked)}
        </button>
      </div>
    </div>
  );
}
