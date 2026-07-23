import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5177, // workbench=5176, tradingview-inspired=5175
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
  build: {
    chunkSizeWarningLimit: 4000, // monaco is bundled locally (no CDN)
  },
});
