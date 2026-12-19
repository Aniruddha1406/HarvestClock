import type { Farm } from "../../services/api"
import { addDays } from "./calendarModel"
import type { DemoPlanPreset } from "./demoPlansData"

export type PlanDraftConfig = {
  name: string
  strategy: string
  asOf: string
  through: string
  cropIds: string[]
  workers: number
  truckKgPerDay: number
  storageCapacityKg: number
  operatingBudgetInr: number
}

export function buildDraftFromFarm(farm: Farm, today: string, preset?: DemoPlanPreset): PlanDraftConfig {
  const maxCropEnd = farm.crops.reduce((m, c) => (c.window_end > m ? c.window_end : m), addDays(today, 7))
  if (!preset) {
    return {
      name: "",
      strategy: "best_winter",
      asOf: today,
      through: maxCropEnd >= today ? maxCropEnd : addDays(today, 7),
      cropIds: farm.crops.map(c => c.id),
      workers: farm.resources.workers,
      truckKgPerDay: farm.resources.truck_kg_per_day,
      storageCapacityKg: farm.resources.storage.capacity_kg,
      operatingBudgetInr: Math.round(farm.resources.operating_budget_paise / 100),
    }
  }
  const presetCropNames = new Set(preset.record.crops.map(c => c.name.toLowerCase()))
  const matchedIds = farm.crops
    .filter(c => presetCropNames.has(c.name.toLowerCase()))
    .map(c => c.id)
  return {
    name: `${preset.name} (Custom)`,
    strategy: preset.strategy,
    asOf: today,
    through: maxCropEnd >= today ? maxCropEnd : addDays(today, 7),
    cropIds: matchedIds.length > 0 ? matchedIds : farm.crops.map(c => c.id),
    workers: preset.record.resources.workers,
    truckKgPerDay: preset.record.resources.truck_kg_per_day,
    storageCapacityKg: preset.record.resources.storage.capacity_kg,
    operatingBudgetInr: Math.round(preset.record.operating_budget_paise / 100),
  }
}

