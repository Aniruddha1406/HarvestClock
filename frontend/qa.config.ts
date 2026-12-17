import { defineConfig } from "@playwright/test"
export default defineConfig({
  testDir: "./checks",
  timeout: 60000,
  use: { channel: process.env.PW_CHANNEL || undefined, baseURL: "http://localhost:5173" },
  webServer: { command: "npm run dev -- --strictPort", url: "http://localhost:5173", reuseExistingServer: true },
})
