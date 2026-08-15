import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// REST·WS는 c2_server(8000)로 프록시 — 개발 중 CORS 회피
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://localhost:8000",
      "/snapshots": "http://localhost:8000",
      "/telemetry": { target: "ws://localhost:8000", ws: true },
      "/cmd_vel": { target: "ws://localhost:8000", ws: true },
    },
  },
});
