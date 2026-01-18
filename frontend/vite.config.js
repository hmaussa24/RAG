import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/ask": "http://localhost:8000",
      "/ingest": "http://localhost:8000",
      "/repos": "http://localhost:8000",
      "/reindex": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/stats": "http://localhost:8000",
      "/chunks": "http://localhost:8000",
      "/local-repos": "http://localhost:8000",
      "/ingest-local": "http://localhost:8000"
    }
  }
});

