import type { ReactNode } from "react";
import type { BySide } from "../../api";
import { Felt, type FeltProps, type ShownTrick } from "../../game/Felt";
import tableStyles from "../../game/Table.module.css";
import { GameOver, TablePage } from "../../game/TablePage";
import { Tricks } from "../../game/Tricks";
import { namer, otherSide, sideOf } from "../../game/words";
import { Card } from "./Card";
import { cardName, isSpade } from "./cards";
import styles from "./Table.module.css";
import { Turn } from "./Turn";
import type { Deck, FinishedHand, Game, Trick, View } from "./types";
import { bidName, resultOf, scoreName, sideBid, takenBy, takenBySide } from "./words";

/** A game in play, or just over, as the player in `view.seat` sees it. */
export function Table({ game, view }: { game: Game; view: View }) {
  const name = namer(game, view.seat);
  const { deck } = game.house_rules;
  const [us, them] = [sideOf(view.seat), otherSide(sideOf(view.seat))];
  const tricks = (of: Trick[]) => (
    <Tricks tricks={of.map(shownTrick)} name={name} draw={drawCard(deck, true)} say={cardName} />
  );
  return (
    <div className={styles.cards}>
      <TablePage
        game={game}
        view={view}
        score={<Score game={game} {...view} />}
        felt={(at) => <HandOnFelt game={game} view={view} name={name} {...at} />}
        ending={
          <GameOver
            ours={view.scores[us].points}
            theirs={view.scores[them].points}
            scoreName={scoreName}
          />
        }
        lastHand={
          view.last_hand && (
            <LastHand hand={view.last_hand} us={us}>
              {tricks(view.last_hand.completed_tricks)}
            </LastHand>
          )
        }
        turn={(props) => (
          <Turn key={game.game_id} {...props} view={view} name={name} rules={game.house_rules} />
        )}
        tricks={tricks(view.completed_tricks)}
      />
    </div>
  );
}

export const drawCard = (deck: Deck, isSmall: boolean) => (card: string) => (
  <Card card={card} isSmall={isSmall} isWild={!card.endsWith("S") && isPlainSpade(card, deck)} />
);

/** A spade by the rules of this deck, though not a joker, which nobody takes for anything else. */
const isPlainSpade = (card: string, deck: Deck) => !card.endsWith("J") && isSpade(card, deck);

export const shownTrick = ({ plays, winner }: Trick): ShownTrick => ({
  plays: plays.map(({ seat, card }) => ({ seat, piece: card })),
  winner,
});

interface ScoreProps
  extends Pick<View, "phase" | "seat" | "scores" | "bids" | "completed_tricks" | "spades_broken"> {
  game: Pick<Game, "house_rules">;
  side?: (side: keyof BySide) => ReactNode;
}

/** The state of the hand and the game, for the side in `seat` first. */
export function Score(props: ScoreProps) {
  const { game, phase, seat, scores, bids, completed_tricks: tricks, spades_broken } = props;
  const us = sideOf(seat);
  const { side: sideName = (side) => (side === us ? "Us" : "Them") } = props;
  const { points_to_win, bag_penalty, bags_per_penalty } = game.house_rules;
  const isPlaying = phase === "PLAYING";
  return (
    <div className={`${tableStyles.score} ${styles.score}`}>
      <table>
        <thead>
          <tr>
            <td />
            <th scope="col">Points</th>
            <th scope="col">Bags</th>
            {isPlaying && <th scope="col">Bid</th>}
            {isPlaying && <th scope="col">Took</th>}
          </tr>
        </thead>
        <tbody>
          {([us, otherSide(us)] as const).map((side) => (
            <tr key={side}>
              <th scope="row">{sideName(side)}</th>
              <td>{scores[side].points}</td>
              <td>
                {scores[side].bags}
                {bag_penalty > 0 && <span className={tableStyles.needed}>/{bags_per_penalty}</span>}
              </td>
              {isPlaying && <td className={styles.sideBid}>{sideBid(bids, side)}</td>}
              {isPlaying && <td>{takenBySide(tricks, side)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <div className={tableStyles.contract}>
        <span>First to {points_to_win}</span>
        {isPlaying && spades_broken && <span>Spades broken</span>}
      </div>
    </div>
  );
}

interface HandOnFeltProps extends Omit<FeltProps, "view" | "trick" | "isOver" | "draw" | "say"> {
  game: Pick<Game, "seats" | "house_rules">;
  view: Pick<
    View,
    "phase" | "seat" | "dealer" | "to_act" | "bids" | "current_trick" | "completed_tricks"
  >;
}

/** The felt with each player's bid, and the trick, on it. */
export function HandOnFelt({ under, ...props }: HandOnFeltProps) {
  const { view, game } = props;
  const current = view.current_trick?.plays.length ? view.current_trick : null;
  // Until somebody leads, leave the last trick where everybody can see it.
  const trick = view.phase === "PLAYING" ? (current ?? view.completed_tricks.at(-1)) : undefined;
  return (
    <Felt
      {...props}
      trick={trick && shownTrick(trick)}
      isOver={!current}
      draw={drawCard(game.house_rules.deck, false)}
      say={cardName}
      under={(seat) => (
        <>
          <SeatBid view={view} seat={seat} />
          {under?.(seat)}
        </>
      )}
    />
  );
}

function SeatBid({ view, seat }: { view: HandOnFeltProps["view"]; seat: number }) {
  const bid = view.bids.find((each) => each.seat === seat);
  if (!bid) return null;
  return (
    <span className={tableStyles.bid}>
      Bid {bidName(bid)}
      {view.phase === "PLAYING" && `, took ${takenBy(view.completed_tricks, seat)}`}
    </span>
  );
}

function LastHand(props: { hand: FinishedHand; us: keyof BySide; children: ReactNode }) {
  const { hand, us, children } = props;
  return (
    <details className={tableStyles.tricks}>
      <summary>
        Last hand: {resultOf(hand, us, "We")} {resultOf(hand, otherSide(us), "They")}
      </summary>
      {children}
    </details>
  );
}
