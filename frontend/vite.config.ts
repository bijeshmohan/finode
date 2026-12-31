/// <reference types="vitest/config" />
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

// What every app and the server share (shared/README.md): `@shared/…`, the same name as in tsconfig.json.
const shared = fileURLToPath(new URL("../shared", import.meta.url));

export default defineConfig({
  resolve: { alias: { "@shared": shared } },
  plugins: [
    react(),
    // Installable to the home screen. The service worker caches the app's own files only, never /api: finode works
    // online only and never keeps your books on the device.
    VitePWA({
      // A new version waits until the page is left (src/app/update.ts) rather than reloading an open screen.
      registerType: "prompt",
      // Registered in main.tsx, where a failure is caught: the app works online without it.
      injectRegister: false,
      includeAssets: ["favicon.svg", "apple-touch-icon.png", "icon-192.png", "icon-512.png"],
      manifest: {
        name: "finode",
        short_name: "finode",
        start_url: "/",
        scope: "/",
        display: "standalone",
        background_color: "#f4f5f2",
        theme_color: "#f4f5f2",
        icons: [
          // finode's icon, A · Ledger F (the owner's pick, 2026-12-13; scripts/app-icon.py), light; the bars sit inside the maskable safe zone.
          { src: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
          { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any maskable" },
          { src: "/favicon.svg", sizes: "any", type: "image/svg+xml" },
        ],
      },
      workbox: {
        // Every path Traefik sends to the API (compose.yaml; backend/tests/guards/test_compose_routes.py holds the two together).
        navigateFallbackDenylist: [/^\/(api|mcp)(\/|$)/, /^\/\.well-known\//, /^\/(docs|redoc|openapi\.json)$/],
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
      },
    }),
  ],
  server: {
    // Development only: the API runs on `uv run fastapi dev`; in production Traefik sends /api to it on the same address.
    proxy: { "/api": "http://localhost:8000" },
    // The dev server serves only what is under frontend/ unless told.
    fs: { allow: [".", shared] },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    // Every line and branch of the app is run by a test (the owner's rule, 2026-12-30). What no test can reach says why
    // where it stands: `/* v8 ignore next -- @preserve: … */`.
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/**/fixtures.ts", "src/lib/cases.ts", "**/*.d.ts"],
      reporter: [["text", { skipFull: true }]],
      thresholds: { 100: true },
    },
  },
});
