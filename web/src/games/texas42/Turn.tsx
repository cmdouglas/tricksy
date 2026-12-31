import { Fragment, useState } from "react";
import type { TurnProps } from "../../game/TablePage";
import { Turn as AnyTurn, statusOf } from "../../game/Turn";
import styles from "../../game/Turn.module.css";
import { atStart, capital } from "../../game/words";
import { Tile, turned } from "./Tile";
import type { Move, View } from "./types";
import { bidName, contractName, suitName } from "./words";

interface Props extends TurnProps {
  view: View;
  name: (seat: number) => string;
}

type Of<Kind extends Move["kind"]> = Extract<Move, { kind: Kind }>;

const ofKind = <Kind extends Move["kind"]>(moves: Move[], kind: Kind) =>
  moves.filter((move): move is Of<Kind> => move.kind === kind);

export function Turn(props: Props) {
  const { version, view, name } = props;
  return (
    <AnyTurn
      {...props}
      seat={view.seat}
      status={statusOf(view, name, (isMine) => taskOf(view, name, isMine))}
      isMine={view.legal_moves.length > 0}
      hand={view.hand ?? []}
      noun="tile"
      draw={(tile) => <Tile domino={tile} />}
      turned={turned}
      plays={ofKind(view.legal_moves, "PLAY_DOMINO").map((move) => ({
        piece: move.domino,
        move,
        as: move.declared_suit === null ? undefined : suitName(move.declared_suit),
      }))}
    >
      <Fragment key={version}>
        <Bidding {...props} />
        <Answer {...props} />
        <Declare {...props} />
      </Fragment>
    </AnyTurn>
  );
}

function Bidding({ view, busy, onMove }: Props) {
  const bids = ofKind(view.legal_moves, "BID");
  const [pass] = ofKind(view.legal_moves, "PASS");
  const [picked, setPicked] = useState<Of<"BID"> | null>(null);
  if (bids.length === 0 && !pass) return null;

  const groups = Map.groupBy(bids, (bid) =>
    bid.marks === null ? "Points" : bid.contract ? capital(contractName(bid.contract)) : "Marks",
  );
  return (
    <div className={styles.panel}>
      {[...groups].map(([title, group]) => (
        <fieldset key={title} disabled={busy}>
          <legend>{title === "Points" || title === "Marks" ? title : `${title}, in marks`}</legend>
          {group.map((bid) => (
            <button
              key={bidName(bid)}
              type="button"
              className={styles.choice}
              aria-label={bidName(bid)}
              aria-pressed={bid === picked}
              onClick={() => setPicked(bid)}
            >
              {bid.points ?? bid.marks}
            </button>
          ))}
        </fieldset>
      ))}
      {groups.has("Marks") && (
        <p className={styles.hint}>
          If a bid in marks wins, you then choose what to play. Nobody is told before that.
        </p>
      )}
      <div className={styles.actions}>
        {pass && (
          <button type="button" className="quiet" disabled={busy} onClick={() => onMove(pass)}>
            Pass
          </button>
        )}
        {bids.length > 0 && (
          <button type="button" disabled={busy || !picked} onClick={() => picked && onMove(picked)}>
            Bid {picked && bidName(picked)}
          </button>
        )}
      </div>
    </div>
  );
}

function Answer({ view, name, busy, onMove }: Props) {
  const answers = ofKind(view.legal_moves, "CONFIRM_BID");
  if (answers.length === 0 || !view.pending_bid) return null;
  return (
    <div className={styles.panel}>
      <p>
        {atStart(name(view.pending_bid.seat))} would like to bid{" "}
        <strong>{bidName(view.pending_bid)}</strong>. Do you agree?
      </p>
      <div className={styles.actions}>
        {answers.map((move) => (
          <button
            key={String(move.accept)}
            type="button"
            className={move.accept ? "" : "quiet"}
            disabled={busy}
            onClick={() => onMove(move)}
          >
            {move.accept ? "Agree" : "Refuse"}
          </button>
        ))}
      </div>
    </div>
  );
}

function Declare({ view, busy, onMove }: Props) {
  const choices = ofKind(view.legal_moves, "DECLARE_CONTRACT");
  const [picked, setPicked] = useState<Of<"DECLARE_CONTRACT"> | null>(null);
  if (choices.length === 0) return null;
  const label = ({ contract, trump }: Of<"DECLARE_CONTRACT">) =>
    capital(trump === null ? contractName(contract) : suitName(trump));
  const [trumps, others] = [true, false].map((hasTrump) =>
    choices.filter((move) => (move.trump !== null) === hasTrump),
  );
  return (
    <div className={styles.panel}>
      <Choices title="Trump" moves={trumps} {...{ label, picked, busy }} onPick={setPicked} />
      <Choices title="Or play" moves={others} {...{ label, picked, busy }} onPick={setPicked} />
      <div className={styles.actions}>
        <button type="button" disabled={busy || !picked} onClick={() => picked && onMove(picked)}>
          {!picked
            ? "Choose one"
            : picked.trump === null
              ? `Play ${label(picked).toLowerCase()}`
              : `Play with ${label(picked).toLowerCase()} as trump`}
        </button>
      </div>
    </div>
  );
}

interface ChoicesProps {
  title: string;
  moves: Of<"DECLARE_CONTRACT">[] | undefined;
  label: (move: Of<"DECLARE_CONTRACT">) => string;
  picked: Of<"DECLARE_CONTRACT"> | null;
  busy: boolean;
  onPick: (move: Of<"DECLARE_CONTRACT">) => void;
}

function Choices({ title, moves, label, picked, busy, onPick }: ChoicesProps) {
  if (!moves?.length) return null;
  return (
    <fieldset disabled={busy}>
      <legend>{title}</legend>
      {moves.map((move) => (
        <button
          key={label(move)}
          type="button"
          className={styles.choice}
          aria-pressed={move === picked}
          onClick={() => onPick(move)}
        >
          {label(move)}
        </button>
      ))}
    </fieldset>
  );
}

function taskOf(view: View, name: (seat: number) => string, isMine: boolean): string {
  if (view.phase === "DECLARING")
    return view.contract ? "to choose trump" : "to choose what to play";
  if (view.pending_bid) return `to answer ${name(view.pending_bid.seat)}`;
  // Only a dealer whom everybody else has passed cannot.
  const mustBid = isMine && !view.legal_moves.some((move) => move.kind === "PASS");
  return mustBid ? "to bid, and you cannot pass" : "to bid";
}
