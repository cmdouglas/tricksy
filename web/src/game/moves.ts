import { api, type Game, type Move } from "../api";
import { useChange } from "./queries";

/** Makes moves in `game`, as of the version of it that is on show. */
export function useMoves({ game_id: id, version }: Game) {
  const now = version ?? 0;
  const move = useChange(id, (input: { version: number; move: Move }) =>
    api.move(id, input.version, input.move),
  );
  return {
    busy: move.isPending,
    error: move.error,
    /** Says whether the move was accepted. */
    onMove: (chosen: Move) =>
      move.mutateAsync({ version: now, move: chosen }).then(
        () => true,
        () => false,
      ),
  };
}
