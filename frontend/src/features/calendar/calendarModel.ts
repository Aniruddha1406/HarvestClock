import type { components } from "../../types/api"

export type OptimizationResult = components["schemas"]["OptimizationResult"]
export type Farm = components["schemas"]["Farm"]
export type Markets = components["schemas"]["Markets"]
export type WeatherForecast = components["schemas"]["WeatherForecast"]
export type Allocation = components["schemas"]["Allocation"]

export type CalendarDay = {
  date: string
  allocations: Allocation[]
  harvestedKg: number
  soldKg: number
  workers: number
  truckKg: number
  storageKg: number
  netPaise: number
  weather?: WeatherForecast["days"][number]
  conflicts: string[]
}

export const addDays = (iso: string, count: number) => {
  const date = new Date(`${iso}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + count)
  return date.toISOString().slice(0, 10)
}

export const formatDay = (iso: string, options: Intl.DateTimeFormatOptions = {}) =>
  new Intl.DateTimeFormat("en-IN", { timeZone: "UTC", day: "numeric", month: "short", ...options }).format(new Date(`${iso}T00:00:00Z`))

export const formatMoney = (paise: number) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(paise / 100)

export function buildCalendarDays(
  result: OptimizationResult,
  farm: Farm,
  weather?: WeatherForecast,
  start = weather?.as_of ?? result.explanation.assumptions[0]?.match(/\d{4}-\d{2}-\d{2}/)?.[0] ??
    result.plan.allocations.map(a => a.harvest_day).sort()[0] ?? new Date().toISOString().slice(0, 10),
  count = 14,
): CalendarDay[] {
  const resources = farm.resources
  const weatherByDate = new Map(weather?.days.map(day => [day.day, day]) ?? [])
  return Array.from({ length: count }, (_, offset) => {
    const date = addDays(start, offset)
    const harvesting = result.plan.allocations.filter(item => item.harvest_day === date)
    const selling = result.plan.allocations.filter(item => item.sale_day === date)
    const held = result.plan.allocations.filter(item => item.harvest_day <= date && item.sale_day > date)
    const harvestedKg = harvesting.reduce((sum, item) => sum + item.quantity_kg, 0)
    const soldKg = selling.reduce((sum, item) => sum + item.quantity_kg, 0)
    const workers = harvesting.reduce((sum, item) => sum + item.workers, 0)
    const conflicts: string[] = []
    if (workers > resources.workers) conflicts.push(`Worker demand ${workers} exceeds ${resources.workers} available`)
    if (soldKg > resources.truck_kg_per_day) conflicts.push(`Dispatch ${soldKg} kg exceeds ${resources.truck_kg_per_day} kg truck capacity`)
    const storageKg = held.reduce((sum, item) => sum + item.quantity_kg, 0)
    if (storageKg > resources.storage.capacity_kg) conflicts.push(`Stored ${storageKg} kg exceeds ${resources.storage.capacity_kg} kg capacity`)
    const netPaise = selling.reduce((sum, item) => sum + item.net_paise, 0)
    return {
      date,
      allocations: result.plan.allocations.filter(item => item.harvest_day === date || item.sale_day === date),
      harvestedKg,
      soldKg,
      workers,
      truckKg: soldKg,
      storageKg,
      netPaise,
      weather: weatherByDate.get(date),
      conflicts,
    }
  })
}

export function getPlanWarnings(result: OptimizationResult, farm: Farm): string[] {
  const warnings = [...result.warnings]
  const explicitInfeasible = result.warnings.some(warning => /infeasible|no feasible/i.test(warning))
  if (!result.plan.allocations.length && !explicitInfeasible) warnings.push("The optimizer returned no scheduled allocations.")
  for (const crop of farm.crops) {
    const assigned = result.plan.allocations.filter(item => item.crop_id === crop.id).reduce((sum, item) => sum + item.quantity_kg, 0)
    if (assigned < crop.quantity_kg) warnings.push(`${crop.name}: ${crop.quantity_kg - assigned} kg of ${crop.quantity_kg} kg is not scheduled.`)
  }
  return [...new Set(warnings)]
}
