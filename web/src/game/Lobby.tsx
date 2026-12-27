import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Game } from "../api";
import { RulesSummary } from "../rules/RulesSummary";
import { meQuery } from "../session";
import styles from "./Lobby.module.css";
import { useChange } from "./queries";
import { explainRefusal, SEATS } from "./words";

/** A table still filling up. The seat that fills it deals. */
export function Lobby({ game }: { game: Game }) {
  const me = useQuery(meQuery).data;
  const id = game.game_id;
  const join = useChange(id, (seat: number) => api.join(id, seat));
  const addBots = useChange(id, async (seats: number[]) => {
    let latest = game;
    for (const seat of seats) latest = await api.addBot(id, seat);
    return latest;
  });

  const seated = game.seats.some((s) => s.player_id === me?.player_id);
  const seats = Array.from({ length: game.seat_count }, (_, seat) => seat);
  const open = seats.filter((seat) => !game.seats.some((s) => s.seat === seat));
  const busy = join.isPending || addBots.isPending;
  const refusal = join.error ?? addBots.error;

  return (
    <div className={styles.page}>
      <h1>
        Table <span className="code">{game.game_id}</span>
      </h1>
      <p>
        {seated
          ? "The game starts when every seat is taken."
          : "Choose a seat. Your partner is the player opposite."}
      </p>
      <div className={styles.table}>
        {seats.map((seat) => {
          const player = game.seats.find((s) => s.seat === seat);
          return (
            <section key={seat} className={styles.seat} data-seat={seat} aria-label={SEATS[seat]}>
              <span className={styles.where}>{SEATS[seat]}</span>
              {player ? (
                <strong>
                  {player.username}
                  {player.player_id === me?.player_id && " (you)"}
                  {player.is_bot && " (bot)"}
                </strong>
              ) : !seated ? (
                <button type="button" disabled={busy} onClick={() => join.mutate(seat)}>
                  Sit here
                </button>
              ) : game.allow_bots ? (
                <button
                  type="button"
                  className="quiet"
                  disabled={busy}
                  onClick={() => addBots.mutate([seat])}
                >
                  Add bot
                </button>
              ) : (
                <em>Empty</em>
              )}
            </section>
          );
        })}
      </div>
      {refusal && <p role="alert">{explainRefusal(refusal)}</p>}
      {seated && game.allow_bots && open.length > 1 && (
        <button type="button" disabled={busy} onClick={() => addBots.mutate(open)}>
          Fill the empty seats with bots
        </button>
      )}
      {seated && <Share />}
      <section>
        <h2>This table's rules</h2>
        <RulesSummary rules={game.house_rules} />
      </section>
    </div>
  );
}

function Share() {
  const [copied, setCopied] = useState(false);
  const link = window.location.href;
  return (
    <section className={styles.share}>
      <h2>Ask people to join</h2>
      <p>Send them this link. Anybody who has it can take a seat.</p>
      <div>
        <input
          readOnly
          aria-label="Link to this table"
          value={link}
          onFocus={(event) => event.currentTarget.select()}
        />
        <button
          type="button"
          className="quiet"
          onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true))}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
    </section>
  );
}
