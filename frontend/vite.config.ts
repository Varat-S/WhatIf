import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server binds to localhost only (not 0.0.0.0): the app is for local
// use and must not be reachable from other hosts without auth (brief, Req 13.5).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      // Forward API calls to the backend during development.
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
      },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
