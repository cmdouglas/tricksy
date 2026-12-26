import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { FakeWorker } from "./test-worker";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

// jsdom has no workers.
globalThis.Worker = FakeWorker as unknown as typeof Worker;

// Nor media queries. Nothing moves in a test.
globalThis.matchMedia ??= () => ({ matches: true }) as MediaQueryList;
