import type { News } from "../../game/news";
import { atStart, capital, namer, otherSide, sideOf } from "../../game/words";
import type { Game, Result, View } from "./types";
import { bidName, scoreName, sideBid, signed, takenBy } from "./words";

/** What happened as `before` became `after`, one step of the game later. */
export function newsBetween(before: View, after: View, game: Pick<Game, "seats">): News | null {
  if (after.phase === "GAME_OVER") return before.phase === "GAME_OVER" ? null : resultIn(after);
  if (JSON.stringify(before.last_hand) !== JSON.stringify(after.last_hand)) return handIn(after);
  const name = (seat: number) => atStart(namer(game, after.seat)(seat));
  return (
    bidIn(before, after, name) ?? trickIn(before, after, name) ?? brokenIn(before, after, name)
  );
}

const said = (title: string, detail: string, tone: News["tone"] = "neutral"): News => ({
  title,
  detail,
  tone,
  isResult: false,
  lasts: 1_800,
});

function resultIn({ scores, seat }: View): News {
  const us = sideOf(seat);
  const [ours, theirs] = [scores[us].points, scores[otherSide(us)].points];
  const won = ours > theirs;
  return {
    ...said(won ? "You won" : "You lost", `${scoreName(ours)} to ${theirs}`, won ? "good" : "bad"),
    isResult: true,
    lasts: 4_000,
  };
}

function handIn({ last_hand: hand, seat }: View): News | null {
  if (!hand) return null;
  const us = sideOf(seat);
  const [ours, theirs] = [hand.results[us], hand.results[otherSide(us)]];
  const bags = penaltyIn(ours, theirs);
  return {
    ...said(
      outcomeOf(ours, !/\d/.test(sideBid(hand.bids, us))),
      `${signed(ours.points)} for us, ${signed(theirs.points)} for them${bags}`,
      ours.points > 0 ? "good" : "bad",
    ),
    lasts: bags ? 3_200 : 2_400,
  };
}

/** A side whose bids were both nil has nothing else to make. */
function outcomeOf({ bid_points, nil_points }: Result, isOnlyNil: boolean): string {
  if (isOnlyNil) return nil_points > 0 ? "Nil made" : "Nil failed";
  return bid_points > 0 ? "Bid made" : "Set";
}

function penaltyIn(ours: Result, theirs: Result): string {
  const cost = (whose: string, { penalty }: Result) =>
    penalty < 0 ? [`bags cost ${whose} ${-penalty}`] : [];
  const costs = [...cost("us", ours), ...cost("them", theirs)];
  return costs.length > 0 ? `. ${capital(costs.join(" and "))}` : "";
}

type Named = (seat: number) => string;

function bidIn(before: View, after: View, name: Named): News | null {
  const bid = after.bids.at(-1);
  if (after.bids.length <= before.bids.length || bid?.tricks !== 0) return null;
  const how = bid.blind ? ", without looking" : "";
  return said(capital(bidName(bid)), `${name(bid.seat)} bid to take no tricks${how}`);
}

/** Only the trick that costs somebody their nil. */
function trickIn(before: View, after: View, name: Named): News | null {
  const { completed_tricks: tricks, bids, seat } = after;
  if (tricks.length <= before.completed_tricks.length) return null;
  const winner = tricks.at(-1)?.winner ?? null;
  const bid = bids.find((each) => each.seat === winner);
  if (winner === null || bid?.tricks !== 0 || takenBy(tricks, winner) !== 1) return null;
  const isOurs = sideOf(winner) === sideOf(seat);
  return said(
    `${capital(bidName(bid))} failed`,
    `${name(winner)} took a trick`,
    isOurs ? "bad" : "good",
  );
}

function brokenIn(before: View, after: View, name: Named): News | null {
  if (before.spades_broken || !after.spades_broken) return null;
  const trick = after.current_trick?.plays.length
    ? after.current_trick
    : after.completed_tricks.at(-1);
  const by = trick?.plays.at(-1);
  return by ? said("Spades broken", `${name(by.seat)} played a spade`) : null;
}
