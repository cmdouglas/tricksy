import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { api, type Person } from "../api";
import styles from "./PlayerSearch.module.css";

/** The server looks for no less. */
const SHORTEST = 2;

/** Finds people by how their username starts, to invite. */
export function PlayerSearch({
  chosen,
  busy = false,
  onChoose,
}: {
  /** People who need not be offered: they are invited, or sitting down, already. */
  chosen: readonly string[];
  busy?: boolean;
  onChoose: (person: Person) => void;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const search = useSettled(text.trim());
  const isLongEnough = search.length >= SHORTEST;
  const found = useQuery({
    queryKey: ["players", search],
    queryFn: () => api.searchPlayers(search),
    enabled: isLongEnough,
    placeholderData: keepPreviousData,
  });
  const people = isLongEnough ? found.data?.filter((p) => !chosen.includes(p.player_id)) : [];

  function choose(person: Person) {
    setText("");
    onChoose(person);
  }

  return (
    <div className={`field ${styles.search}`}>
      <label htmlFor={id}>Find a player</label>
      <input
        id={id}
        type="search"
        value={text}
        placeholder="Start of their username"
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        maxLength={32}
        onChange={(event) => setText(event.target.value)}
        // In a form, this would otherwise send it.
        onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
      />
      {text.trim() !== "" && people && people.length > 0 && (
        <ul className={styles.found} aria-label="Players found">
          {people.map((person) => (
            <li key={person.player_id}>
              <button type="button" disabled={busy} onClick={() => choose(person)}>
                <span>{person.username}</span>
                <span aria-hidden="true">Invite</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <small role="status">
        {found.isError
          ? "Cannot search just now. Try again in a moment."
          : isLongEnough && people?.length === 0 && !found.isPlaceholderData
            ? `Nobody else to invite has a name that starts with "${search}".`
            : ""}
      </small>
    </div>
  );
}

/** People already invited, each with a way to change that. */
export function Invited({
  people,
  busy = false,
  onRemove,
}: {
  people: readonly Person[];
  busy?: boolean;
  onRemove: (person: Person) => void;
}) {
  if (people.length === 0) return null;
  return (
    <ul className={styles.invited} aria-label="Invited">
      {people.map((person) => (
        <li key={person.player_id}>
          <span>{person.username}</span>
          <button
            type="button"
            aria-label={`Do not invite ${person.username}`}
            disabled={busy}
            onClick={() => onRemove(person)}
          >
            {"\u00d7"}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** `value`, once it has stopped changing for a moment, so as not to search for every letter. */
function useSettled(value: string): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), 200);
    return () => clearTimeout(timer);
  }, [value]);
  return settled;
}
