import { DominoBack } from "../../components/Domino";
import { Review as AnyReview } from "../../game/Review";
import { HandOnFelt, Score, Switches, shownTrick } from "./Table";
import { isTrump, Tile, Trumps } from "./Tile";
import type { GameReview, ReviewedHand, View } from "./types";
import { bidName, resultOf } from "./words";

/** A finished game, a trick at a time. */
export function Review({ game, playerId }: { game: GameReview; playerId: string | undefined }) {
  const trumpsIn = (hand: ReviewedHand) => (domino: string) =>
    isTrump(domino, hand.trump, game.house_rules);
  return (
    <AnyReview
      game={game}
      playerId={playerId}
      noun="tile"
      tricksOf={(hand) => hand.completed_tricks.map(shownTrick)}
      draw={(domino, hand) => (
        <Trumps value={trumpsIn(hand)}>
          <Tile domino={domino} />
        </Trumps>
      )}
      back={<DominoBack />}
      titleOf={(hand, name) => `${name(hand.declarer)} bid ${bidName(hand.high_bid)}`}
      score={({ hand, trick, seat, name, sideName }) => (
        <Score
          game={game}
          view={{ ...viewAt(hand, trick, seat), phase: "PLAYING" }}
          name={name}
          side={sideName}
        />
      )}
      felt={({ hand, trick, seat, name, under }) => (
        <Trumps value={trumpsIn(hand)}>
          <HandOnFelt
            game={game}
            view={viewAt(hand, trick, seat)}
            name={name}
            stays
            under={under}
          />
        </Trumps>
      )}
      story={({ hand, trick, name, playersOn }) => {
        const isOver = trick === hand.completed_tricks.length;
        const result = isOver
          ? ` ${resultOf(hand, name, (side) => `${playersOn(side)} take`)}`
          : "";
        return storyOf(hand, trick, name) + result;
      }}
      switches={<Switches />}
    />
  );
}

function storyOf(hand: ReviewedHand, trick: number, name: (seat: number) => string): string {
  const { plays, winner, points } = hand.completed_tricks[trick - 1] ?? {};
  const lead = plays?.[0];
  if (!lead || winner == null) return `${name(hand.dealer)} dealt.`;
  const worth = hand.points_needed
    ? `, worth ${points === 1 ? "1 point" : `${points} points`}`
    : "";
  const took = lead.seat === winner ? "took" : `${name(winner)} took`;
  return `${name(lead.seat)} led and ${took} the trick${worth}.`;
}

/** The hand once `trick` tricks had been played, as the table draws it. */
function viewAt(hand: ReviewedHand, trick: number, seat: number): View {
  const { marks, marks_won: won } = hand;
  const isOver = trick === hand.completed_tricks.length;
  return {
    phase: trick === 0 ? "BIDDING" : "PLAYING",
    seat,
    dealer: hand.dealer,
    to_act: null,
    marks: isOver
      ? {
          north_south: marks.north_south + won.north_south,
          east_west: marks.east_west + won.east_west,
        }
      : marks,
    bids: hand.bids,
    high_bid: hand.high_bid,
    pending_bid: null,
    declined_bids: hand.declined_bids,
    declarer: hand.declarer,
    contract: hand.contract,
    points_needed: hand.points_needed,
    trump: hand.trump,
    hand: null,
    current_trick: null,
    completed_tricks: hand.completed_tricks.slice(0, trick),
    last_hand: null,
    legal_moves: [],
  };
}
