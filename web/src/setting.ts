/** Something the player switches on or off, remembered by this browser. */

import { useSyncExternalStore } from "react";

export interface Setting {
  isOn: () => boolean;
  set: (on: boolean) => void;
  /** `isOn`, for a component, which is drawn again when it changes in this tab or another. */
  use: () => boolean;
}

export function setting(key: string, atFirst: boolean): Setting {
  const isOn = () => (localStorage.getItem(key) ?? (atFirst ? "on" : "off")) === "on";
  const subscribe = (changed: () => void) => {
    // "storage" is the other tabs; they are not told by setItem in their own.
    addEventListener("storage", changed);
    addEventListener(key, changed);
    return () => {
      removeEventListener("storage", changed);
      removeEventListener(key, changed);
    };
  };
  return {
    isOn,
    set(on) {
      localStorage.setItem(key, on ? "on" : "off");
      dispatchEvent(new Event(key));
    },
    use: () => useSyncExternalStore(subscribe, isOn),
  };
}
