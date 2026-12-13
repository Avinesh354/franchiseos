import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api is served from the same origin in development and on Netlify,
// so the session cookie is first-party and no CORS setup is needed.
export default defineConfig({
    plugins: [react()],
    server: { proxy: { "/api": "http://127.0.0.1:8000" } },
    test: { environment: "jsdom" },
});
