import { test, expect } from "@playwright/test"

test("labelled demo farm", async ({ page }) => {
  await page.goto("http://localhost:5173")
  await expect(page.getByText(/Demo data/)).toBeVisible()
  await expect(page.getByRole("listitem")).toHaveCount(6)
})
