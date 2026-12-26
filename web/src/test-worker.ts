/** Stands in for src/live/tick.worker.ts. The page makes one and keeps it, so tests say when it ticks. */
export class FakeWorker {
  static made: FakeWorker[] = [];
  static tick() {
    for (const worker of FakeWorker.made) worker.onmessage?.();
  }

  onmessage: (() => void) | null = null;
  constructor() {
    FakeWorker.made.push(this);
  }
}
