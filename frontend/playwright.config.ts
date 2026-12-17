import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "./e2e",
  use: { channel: process.env.PW_CHANNEL || undefined },
  webServer: {
    command: "npm run dev -- --strictPort",
    url: "http://localhost:5173",
    reuseExistingServer: true,
  },
})
