import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The Vite dev server proxies /v1 to the DPS API. This means the browser
    // talks same-origin, so the API needs no CORS configuration — ADR-0013's
    // "loopback by default, no auth" stance is unchanged. This proxy is a
    // development-time mechanism and does not exist in the built bundle.
    proxy: {
      "/v1": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
});
