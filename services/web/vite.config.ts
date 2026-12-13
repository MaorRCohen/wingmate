import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The dev server sends every session-service path to the API, so the page and the API share one
// origin, as they do in the built app (session-service serves dist/ itself). The key is a regular
// expression (Vite: a key starting with ^). It matches the first path segment only, and the
// segment must end at "/", "?", "#" or the end of the path, so "/memories" is not "/me".
const API_TARGET = "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  build: {
    // dist/ holds index.html and hashed files under assets/ (the cache headers depend on this).
    outDir: "dist",
    assetsDir: "assets",
  },
  server: {
    proxy: {
      "^/(health|terms|auth|me|budget|parts|chat|history|journey|questionnaire|memories|safety)(?=[/?#]|$)":
        {
          target: API_TARGET,
        },
    },
  },
  test: {
    // The tests run the real components in jsdom. The network is never used: each test stubs fetch.
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
    // Coverage is reported (text summary and lcov for Sonar) and never enforced: no thresholds.
    // reportOnFailure: vitest skips the report when a test fails; the report is kept for the CI summary.
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      reporter: ["text", "lcov"],
      reportsDirectory: "coverage",
      reportOnFailure: true,
    },
  },
});
