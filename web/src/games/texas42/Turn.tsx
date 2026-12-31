import { Fragment, type RefObject, useState } from "react";
import { type Aim, Hand } from "../../game/Hand";
import { atStart, capital } from "../../game/words";
import { Tile, turned } from "./Tile";
import styles from "./Turn.module.css";
import type { Move, View } from "./types";
import { bidName, contractName, suitName } from "./words";

interface Props {
  game: string;
  version: number;
  view: View;
  name: (seat: number) => string;
  busy: boolean;
  /** Says whether the move was accepted. */
  onMove: (move: Move) => Promise<boolean>;
  middle: RefObject<HTMLElement | null>;
  onAim: (aim: Aim) => void;
}

type Of<Kind extends Move["kind"]> = Extract<Move, { kind: Kind }>;

const ofKind = <Kind extends Move["kind"]>(moves: Move[], kind: Kind) =>
  moves.filter((move): move is Of<Kind> => move.kind === kind);

/**
 * The player's hand and whatever they can do now. It offers what is in `legal_moves` and nothing
 * else, and it takes two presses to play, or a drag to the table, since nothing can be taken back.
 */
export function Turn(props: Props) {
  const { game, version, view, name, busy, onMove, middle, onAim } = props;
  const plays = ofKind(view.legal_moves, "PLAY_DOMINO");
  const playable = new Set(plays.map((move) => move.domino));
  // A new version is a new question, so what was picked for the last one is forgotten.
  const [picked, setPicked] = useState({ version, tile: "" });
  // With only one tile to play, there is nothing to pick.
  const only = playable.size === 1 ? plays[0]?.domino : undefined;
  const domino = (picked.version === version && picked.tile) || only;
  const waysToPlay = plays.filter((move) => move.domino === domino);

  function drop(tile: string) {
    const [way, another] = plays.filter((move) => move.domino === tile);
    if (way && !another) return onMove(way);
    // It can lead as either end, and only the player knows which.
    setPicked({ version, tile });
    return null;
  }

  return (
    <section className={styles.turn} aria-label="Your hand">
      <p
        role="status"
        className={styles.status}
        data-mine={view.legal_moves.length > 0 || undefined}
      >
        {statusOf(view, name)}
      </p>
      <Hand
        game={`${game}.${view.seat}`}
        hand={view.hand ?? []}
        noun="tile"
        draw={(tile) => <Tile domino={tile} />}
        turned={turned}
        playable={playable}
        picked={domino}
        busy={busy}
        onPick={(tile) => setPicked({ version, tile })}
        middle={middle}
        onAim={onAim}
        onDrop={drop}
      />
      {plays.length > 0 && (
        <div className={styles.actions}>
          {waysToPlay.length === 0 && <span>Pick a tile, or drag it to the table.</span>}
          {waysToPlay.map((move) => (
            <button
              key={move.declared_suit}
              type="button"
              disabled={busy}
              onClick={() => onMove(move)}
            >
              Play {move.domino}
              {move.declared_suit !== null && ` as ${suitName(move.declared_suit)}`}
            </button>
          ))}
        </div>
      )}
      <Fragment key={version}>
        <Bidding {...props} />
        <Answer {...props} />
        <Declare {...props} />
      </Fragment>
    </section>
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

function statusOf(view: View, name: (seat: number) => string): string {
  if (view.to_act === null) return "";
  // No moves means that this is a moment being played back.
  const mine = view.to_act === view.seat && view.legal_moves.length > 0;
  const leading = !view.current_trick?.plays.length;
  const winner = leading ? view.completed_tricks.at(-1)?.winner : null;
  const before = winner == null ? "" : `${atStart(name(winner))} took the trick. `;
  return before + (mine ? `Your turn ${task()}.` : `Waiting for ${name(view.to_act)} ${task()}.`);

  function task() {
    if (view.phase === "DECLARING")
      return view.contract ? "to choose trump" : "to choose what to play";
    if (view.phase === "PLAYING") return leading ? "to lead" : "to play";
    if (view.pending_bid) return `to answer ${name(view.pending_bid.seat)}`;
    // Only a dealer whom everybody else has passed cannot.
    const mustBid = mine && !view.legal_moves.some((move) => move.kind === "PASS");
    return mustBid ? "to bid, and you cannot pass" : "to bid";
  }
}
