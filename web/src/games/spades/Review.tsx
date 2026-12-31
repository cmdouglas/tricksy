import type { BySide } from "../../api";
import { Review as AnyReview } from "../../game/Review";
import { CardBack } from "./Card";
import { cardName, inOrder, isBroken } from "./cards";
import { drawCard, HandOnFelt, Score, shownTrick } from "./Table";
import styles from "./Table.module.css";
import type { GameReview, HouseRules, ReviewedHand, Score as SideScore, View } from "./types";
import { resultOf, sideBid } from "./words";

/** A finished game, a trick at a time. */
export function Review({ game, playerId }: { game: GameReview; playerId: string | undefined }) {
  const { deck } = game.house_rules;
  const sorted = game.hands.map((hand) => ({
    ...hand,
    hands: hand.hands.map((held) => inOrder(held, deck)),
  }));
  return (
    <div className={styles.cards}>
      <AnyReview
        game={{ ...game, hands: sorted }}
        playerId={playerId}
        noun="card"
        tricksOf={(hand) => hand.completed_tricks.map(shownTrick)}
        draw={(card, _, isSmall) => drawCard(deck, isSmall)(card)}
        say={cardName}
        back={<CardBack />}
        titleOf={({ bids }) =>
          `bid ${sideBid(bids, "north_south")} v ${sideBid(bids, "east_west")}`
        }
        score={({ hand, trick, seat, sideName }) => (
          <Score
            game={game}
            {...viewAt(hand, trick, seat, game.house_rules)}
            phase="PLAYING"
            side={sideName}
          />
        )}
        felt={({ hand, trick, seat, name, under }) => (
          <HandOnFelt
            game={game}
            view={viewAt(hand, trick, seat, game.house_rules)}
            name={name}
            stays
            under={under}
          />
        )}
        story={({ hand, trick, name, playersOn }) => {
          const { plays, winner } = hand.completed_tricks[trick - 1] ?? {};
          const lead = plays?.[0]?.seat;
          if (lead === undefined || winner == null) return `${name(hand.dealer)} dealt.`;
          const took = lead === winner ? "took" : `${name(winner)} took`;
          const story = `${name(lead)} led and ${took} the trick.`;
          if (trick < hand.completed_tricks.length) return story;
          const result = (side: keyof BySide) => resultOf(hand, side, playersOn(side));
          return `${story} ${result("north_south")} ${result("east_west")}`;
        }}
      />
    </div>
  );
}

/** The hand once `trick` tricks had been played, as the table draws it. */
function viewAt(hand: ReviewedHand, trick: number, seat: number, rules: HouseRules) {
  const isOver = trick === hand.completed_tricks.length;
  const after = (side: keyof BySide): SideScore => {
    const [{ points, bags }, result] = [hand.scores[side], hand.results[side]];
    return {
      points: points + result.points,
      bags: (bags + result.bags) % rules.bags_per_penalty,
    };
  };
  const tricks = hand.completed_tricks.slice(0, trick);
  return {
    phase: (trick === 0 ? "BIDDING" : "PLAYING") as View["phase"],
    seat,
    dealer: hand.dealer,
    to_act: null,
    scores: isOver
      ? { north_south: after("north_south"), east_west: after("east_west") }
      : hand.scores,
    bids: hand.bids,
    spades_broken: isBroken(tricks, rules.deck),
    current_trick: null,
    completed_tricks: tricks,
  };
}
