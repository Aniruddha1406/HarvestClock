import { test, expect } from "@playwright/test"

for (const width of [1920, 1440, 900, 390, 375]) {
  test("rendered pages at " + width + "px", async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 })
    await page.emulateMedia({ reducedMotion: "reduce" })
    const errors: string[] = []
    page.on("pageerror", e => errors.push(e.message))
    async function capture(name: string) {
      await page.evaluate(() => document.fonts.ready)
      for (const image of await page.locator("img").all()) {
        await image.scrollIntoViewIfNeeded()
        await image.evaluate(async node => {
          const img = node as HTMLImageElement
          try {
            await img.decode()
          } catch {
            throw new Error(`Image failed to decode: ${img.currentSrc || img.src}`)
          }
          if (!img.naturalWidth) throw new Error(`Image has no natural width: ${img.src}`)
        })
      }
      await page.evaluate(() => window.scrollTo(0, 0))
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      await page.screenshot({ path: "test-results/redesign/" + name + "-" + width + ".png", fullPage: true })
    }
    await page.goto("/")
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Every crop has")
    await capture("landing")
    await page.getByRole("button", { name: /^Explore Demo Farm$/ }).first().click()
    await expect(page.getByText("Illustrative plan · not a live estimate")).toBeVisible()
    await expect(page.locator('[data-integration-slot="farm-map"]')).toHaveCount(1)
    await capture("dashboard")
    await page.goto("/app/farm")
    await expect(page.locator("[data-crop-card]")).toHaveCount(6)
    await capture("crops")
    await page.goto("/onboarding")
    await expect(page.getByRole("heading", { name: "Tell us about your farm" })).toBeVisible()
    await capture("onboarding")
    for (const [label, value] of [["Farm name","Winter Fields"],["Area (hectares)","3"],["State","West Bengal"],["District","Hooghly"],["Latitude","22.9"],["Longitude","88.39"]]) await page.getByLabel(label, { exact: true }).fill(value)
    await page.getByRole("button", { name: "Continue to crops" }).click()
    await page.getByRole("button", { name: "Add a crop" }).click()
    await page.getByRole("button", { name: "Potato", exact: true }).click()
    await expect(page.getByLabel("Crop name")).toHaveValue("Potato")
    await capture("crop-selection")
    expect(errors).toEqual([])
  })
}

