import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const backend = loadEnv(mode, ".", "").BACKEND_URL || "http://localhost:8000";
  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": backend,
        "/ws": { target: backend, ws: true },
      },
    },
    build: { chunkSizeWarningLimit: 900 },
  };
});
