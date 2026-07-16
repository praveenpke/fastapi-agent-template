import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev proxy: the React app talks to the FastAPI backend on :8000.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
    },
  },
});
