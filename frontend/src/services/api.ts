import type { components } from "../types/api"
import farmFixture from "../../../contracts/fixtures/get_farm.response.json"
import planFixture from "../../../contracts/fixtures/optimize.response.json"
import weatherFixture from "../../../contracts/fixtures/get_weather.response.json"
import marketFixture from "../../../contracts/fixtures/get_markets.response.json"

export type Farm = components["schemas"]["Farm"]
export type Crop = components["schemas"]["Crop"]
export type Resource = components["schemas"]["Resource"]
export type Snapshot = { farm: Farm; areaHa: number | null; pristine: boolean }
export interface FarmService {
  preview(): Promise<Farm>
  load(): Promise<Snapshot | null>
  save(snapshot: Snapshot): Promise<Snapshot>
  demo(): Promise<Snapshot>
  intelligence(): Promise<{ plan: components["schemas"]["HarvestPlan"]; result: components["schemas"]["OptimizationResult"]; weather: components["schemas"]["WeatherForecast"]; markets: components["schemas"]["Markets"] }>
}
const key = "harvestclock.frontend.v1"
const clone = <T,>(value: T): T => structuredClone(value)
// Replace this adapter with HTTP calls when farm CRUD is available.
// Area is local metadata, deliberately excluded from the shared Farm DTO.
export const api: FarmService = {
  async preview() { return clone(farmFixture as Farm) },
  async load() {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    try {
      const data = JSON.parse(raw) as Snapshot
      if (!data.farm?.resources?.storage || !Array.isArray(data.farm.crops)) throw new Error()
      return data
    } catch { throw new Error("Saved farm could not be read. Open the demo farm to replace it.") }
  },
  async save(snapshot) {
    localStorage.setItem(key, JSON.stringify(snapshot))
    return clone(snapshot)
  },
  async demo() {
    return this.save({ farm: clone(farmFixture as Farm), areaHa: null, pristine: true })
  },
  async intelligence() {
    return clone({ plan: planFixture.plan, result: planFixture, weather: weatherFixture, markets: marketFixture }) as Awaited<ReturnType<FarmService["intelligence"]>>
  },
}
export const money = (paise: number) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(paise / 100)
export const dateLabel = (value: string) => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" }).format(new Date(value + "T00:00:00+05:30"))
