import { useEffect, useEffectEvent } from "react";

const listeners = new Set<() => void>();
let worker: Worker | undefined;

function onTick(listener: () => void): () => void {
  if (!worker) {
    worker = new Worker(new URL("./tick.worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = () => {
      for (const each of [...listeners]) each();
    };
  }
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** Calls `act` every second while mounted and `active`, even in a hidden tab. */
export function useTick(act: () => void, active = true) {
  const latest = useEffectEvent(act);
  useEffect(() => (active ? onTick(() => latest()) : undefined), [active]);
}
