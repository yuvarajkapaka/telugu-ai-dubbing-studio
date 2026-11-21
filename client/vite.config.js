import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    // Unit tests only; e2e/ is run by Playwright.
    include: ["src/**/*.test.js"],
  },
});
