import { useState } from "react";
import type { TurnProps } from "../../game/TablePage";
import { Turn as AnyTurn, statusOf } from "../../game/Turn";
import turnStyles from "../../game/Turn.module.css";
import { capital } from "../../game/words";
import { CardBack } from "./Card";
import { cardName, inOrder } from "./cards";
import { drawCard } from "./Table";
import styles from "./Turn.module.css";
import type { HouseRules, Move, View } from "./types";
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
      faceDown={view.hand_is_hidden && { count: 13, back: <CardBack /> }}
      plays={view.legal_moves.flatMap((move) =>
        move.kind === "PLAY_CARD" ? [{ piece: move.card, move }] : [],
      )}
    >
      <Bidding key={version} {...props} />
    </AnyTurn>
  );
}

type Choice = Exclude<Move, { kind: "PLAY_CARD" }>;

const nameOf = (choice: Choice) => (choice.kind === "LOOK" ? "look at my hand" : bidName(choice));

function hintOn(picked: Choice | null, { bids, seat }: View): string {
  if (picked?.kind === "LOOK") return "Once you have looked, you can no longer bid blind nil.";
  if (picked?.tricks === 0) {
    const worth = picked.blind ? 200 : 100;
    return `${capital(bidName(picked))}: ${worth} points if you take no tricks at all, and ${worth} lost if you take any.`;
  }
  const partner = bids.find((bid) => bid.seat === (seat + 2) % 4);
  return partner ? `Your partner bid ${bidName(partner)}.` : "Your partner has not bid yet.";
}

function Bidding({ view, busy, onMove }: Props) {
  const choices = view.legal_moves.filter((move) => move.kind !== "PLAY_CARD");
  const [picked, setPicked] = useState<Choice | null>(null);
  if (choices.length === 0)
    return view.hand_is_hidden ? (
      <p className={turnStyles.hint}>
        Your side is far enough behind to bid blind nil, so your hand stays face down until it is
        your turn.
      </p>
    ) : null;
  return (
    <div className={turnStyles.panel}>
      <fieldset disabled={busy}>
        <legend>
          {view.hand_is_hidden
            ? "Look at your hand, or bid blind nil?"
            : "How many tricks will you take?"}
        </legend>
        <div className={view.hand_is_hidden ? styles.unseen : styles.bids}>
          {choices.map((choice) => (
            <button
              key={nameOf(choice)}
              type="button"
              className={turnStyles.choice}
              aria-pressed={choice === picked}
              onClick={() => setPicked(choice)}
            >
              {capital(nameOf(choice))}
            </button>
          ))}
        </div>
      </fieldset>
      <p className={turnStyles.hint}>{hintOn(picked, view)}</p>
      <div className={turnStyles.actions}>
        <button type="button" disabled={busy || !picked} onClick={() => picked && onMove(picked)}>
          {picked?.kind === "LOOK" ? "Look" : "Bid"} {picked?.kind === "BID" && bidName(picked)}
        </button>
      </div>
    </div>
  );
}
