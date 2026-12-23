import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The interface talks to FastAPI through the /api prefix.
// Override the backend address with API_TARGET if uvicorn runs somewhere else.
const target = process.env.API_TARGET || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target, changeOrigin: true } },
  },
  build: { outDir: "dist", sourcemap: false },
});
