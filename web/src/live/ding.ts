/**
 * The sound for "your turn". Off until the player switches it on. Made here rather than played from a
 * file: it is two short notes.
 */

import { useSyncExternalStore } from "react";

const SETTING = "tricksy.ding";
const HEARD = "tricksy.dinged";

let context: AudioContext | undefined;

/** Browsers keep a page silent until somebody presses something on it. */
function wake() {
  context ??= new AudioContext();
  if (context.state !== "running") void context.resume();
}

export const isDingOn = () => localStorage.getItem(SETTING) === "on";

function subscribe(changed: () => void) {
  // "storage" is the other tabs; they are not told by setItem in their own.
  addEventListener("storage", changed);
  addEventListener(SETTING, changed);
  return () => {
    removeEventListener("storage", changed);
    removeEventListener(SETTING, changed);
  };
}

export const useDingSetting = () => useSyncExternalStore(subscribe, isDingOn);

/** Call this from a press: it plays a sample, which also earns the right to make sounds later. */
export function setDing(on: boolean) {
  localStorage.setItem(SETTING, on ? "on" : "off");
  dispatchEvent(new Event(SETTING));
  if (on) {
    wake();
    play();
  }
}

/** After a reload the setting is still on but the page is silent again, until the first press. */
export function wakeOnFirstPress(): () => void {
  const listen = () => isDingOn() && wake();
  listen();
  addEventListener("pointerdown", listen);
  addEventListener("keydown", listen);
  return () => {
    removeEventListener("pointerdown", listen);
    removeEventListener("keydown", listen);
  };
}

/** Dings for one turn, in one tab. `version` tells this turn from the player's others in the game. */
export async function dingFor(gameId: string, version: number | null) {
  // A tab that would be silent leaves the turn for one that would not.
  if (!isDingOn() || context?.state !== "running") return;
  const turn = `${gameId}:${version}`;
  const once = () => {
    const heard = (localStorage.getItem(HEARD) ?? "").split(" ");
    if (heard.includes(turn)) return;
    localStorage.setItem(HEARD, [...heard.slice(-30), turn].join(" "));
    play();
  };
  // Browsers offer locks only over HTTPS or on this computer itself.
  if ("locks" in navigator) await navigator.locks.request(HEARD, once);
  else once();
}

function play() {
  if (!context) return;
  for (const [frequency, delay] of [
    [880, 0],
    [1318.5, 0.13],
  ] as const) {
    const start = context.currentTime + delay;
    const note = new OscillatorNode(context, { frequency });
    const volume = new GainNode(context, { gain: 0 });
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(0.25, start + 0.01);
    volume.gain.exponentialRampToValueAtTime(0.001, start + 0.7);
    note.connect(volume).connect(context.destination);
    note.start(start);
    note.stop(start + 0.7);
  }
}
