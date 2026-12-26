import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    // One origin for the page and the API, as nginx.conf arranges in the built site.
    proxy: {
      "/api": {
        target: process.env.TRICKSY_API_URL ?? "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    // Node 25 has a localStorage of its own, which does nothing and hides jsdom's.
    execArgv: ["--no-experimental-webstorage"],
    setupFiles: "src/test-setup.ts",
  },
});
