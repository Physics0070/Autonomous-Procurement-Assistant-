import { fileURLToPath } from "node:url"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: {
      // Keeps the browser same-origin in development; production points
      // VITE_API_BASE_URL at the deployed backend instead.
      // API_PROXY_TARGET lets the browser tests point at their own backend (see e2e/README.md).
      "/api": { target: process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
})
