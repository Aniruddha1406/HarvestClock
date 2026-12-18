import type { components } from "../../types/api"

type Schemas = components["schemas"]
export type FarmDigitalTwinProps = {
  farm: Schemas["Farm"] | null
  /** ISO calendar date in Asia/Kolkata. */
  asOf: string
  plan?: Schemas["HarvestPlan"] | null
  revisedPlan?: Schemas["HarvestPlan"] | null
  weather?: Schemas["WeatherForecast"] | null
  observations?: Readonly<Partial<Record<string, PlotObservation>>>
  simulatedEvents?: readonly Schemas["CrisisEvent"][]
  crisisEvent?: Schemas["CrisisEvent"] | null
  loading?: boolean
}

export type ScheduleChangeKind = "moved" | "reduced" | "added" | "cancelled" | "unchanged"

export type PlotObservation = {
  source: "demo" | "live"
  maturityPercent?: number
  weatherVulnerability?: { label: string; atRisk: boolean }
  disposition?: "harvested" | "stored"
  recommendedAction?: string
}

export const statuses = {
  healthy: "Healthy",
  approaching: "Approaching harvest",
  harvest: "Harvest recommended",
  risk: "Weather risk",
  complete: "Harvested or stored",
  unknown: "Status unassessed",
} as const

const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" })
export const plotDate = (day: string) => dateFormat.format(new Date(day + "T00:00:00+05:30"))
const daysBetween = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 86_400_000
const eventNames = { frost: "Frost", heavy_rain: "Heavy rain", worker_shortage: "Worker shortage", truck_loss: "Truck loss", storage_loss: "Storage loss" }

export function buildPlots({ farm, asOf, plan, revisedPlan, weather, observations, simulatedEvents, crisisEvent }: FarmDigitalTwinProps) {
  if (!farm) return []
  const currentPlan = plan?.farm_id === farm.id ? plan : null
  const nextPlan = revisedPlan?.farm_id === farm.id ? revisedPlan : null
  const forecast = weather?.farm_id === farm.id ? weather : null
  const allocations = new Map<string, Schemas["Allocation"]>()
  for (const row of currentPlan?.allocations ?? []) {
    const first = allocations.get(row.crop_id)
    if (row.harvest_day >= asOf && (!first || row.harvest_day < first.harvest_day)) {
      allocations.set(row.crop_id, row)
    }
  }
  const allEvents = [
    ...(simulatedEvents ?? []),
    ...(crisisEvent ? [crisisEvent] : []),
  ]

  return farm.crops.map(crop => {
    const observation = Object.hasOwn(observations ?? {}, crop.id) ? observations?.[crop.id] : undefined
    const maturity = observation?.maturityPercent
    const allocation = allocations.get(crop.id)
    const days = daysBetween(asOf, crop.window_start)
    const withinWindow = crop.window_start <= asOf && asOf <= crop.window_end
    const events = allEvents.filter(event => (
      event.day >= asOf && event.day >= crop.window_start && event.day <= crop.window_end &&
      (!event.affected_crop_ids.length || event.affected_crop_ids.includes(crop.id))
    ))
    const simulatedWeather = events.some(event => event.kind === "frost" || event.kind === "heavy_rain")

    let scheduleChange: ScheduleChangeKind | null = null
    if (currentPlan && nextPlan && !observation?.disposition) {
      const origRows = currentPlan.allocations.filter(a => a.crop_id === crop.id)
      const revRows = nextPlan.allocations.filter(a => a.crop_id === crop.id)
      const origKg = origRows.reduce((s, a) => s + a.quantity_kg, 0)
      const revKg = revRows.reduce((s, a) => s + a.quantity_kg, 0)
      const origDays = [...new Set(origRows.map(a => `${a.harvest_day}->${a.sale_day}`))].sort().join(",")
      const revDays = [...new Set(revRows.map(a => `${a.harvest_day}->${a.sale_day}`))].sort().join(",")
      if (origKg > 0 && revKg === 0) scheduleChange = "cancelled"
      else if (origKg === 0 && revKg > 0) scheduleChange = "added"
      else if (revKg < origKg) scheduleChange = "reduced"
      else if (origDays !== revDays) scheduleChange = "moved"
      else scheduleChange = "unchanged"
    }
    const crisisAffected =
      !observation?.disposition &&
      (events.length > 0 || (scheduleChange !== null && scheduleChange !== "unchanged"))
    const vulnerability = observation?.weatherVulnerability
    let status: keyof typeof statuses = "unknown"
    if (observation?.disposition) status = "complete"
    else if (vulnerability?.atRisk) status = "risk"
    else if (allocation?.harvest_day === asOf) status = "harvest"
    else if (withinWindow || (days >= 1 && days <= 3)) status = "approaching"
    else if (days > 3) status = "healthy"

    const upcoming = (forecast?.days ?? []).filter(day => (
      day.day >= asOf && day.day >= crop.window_start && day.day <= crop.window_end
    ))
    const frost = upcoming.length ? Math.max(...upcoming.map(day => day.frost_risk_pct)) : null
    const weatherContext = frost === null ? null : `Farm forecast · up to ${frost}% frost risk during the remaining window`
    const planLabel = currentPlan?.source === "demo" ? "Demo plan" : (currentPlan?.status === "approved" ? "Approved plan" : "Draft plan")
    let action: string
    if (observation?.disposition) action = observation.disposition === "stored" ? "Stored · review dispatch" : "Harvest recorded"
    else if (observation?.recommendedAction) action = observation.recommendedAction
    else if (vulnerability?.atRisk) action = "Review weather risk before harvesting"
    else if (allocation) action = `${planLabel} · harvest ${allocation.harvest_day === asOf ? "today" : plotDate(allocation.harvest_day)}`
    else if (withinWindow) action = "Review harvest options"
    else if (days > 0) action = "Monitor until the harvest window"
    else action = "Review crop · window has closed"

    return {
      crop, status, action, weatherContext, simulatedWeather,
      crisisAffected, scheduleChange,
      vulnerability: vulnerability?.label ?? "Crop vulnerability unassessed",
      maturity: typeof maturity === "number" && Number.isFinite(maturity) && maturity >= 0 && maturity <= 100 ? maturity : null,
      demo: farm.source === "demo" || crop.source === "demo" || observation?.source === "demo" || currentPlan?.source === "demo" || forecast?.source === "demo",
      events: events.map(event => `${eventNames[event.kind]} · ${plotDate(event.day)} · ${event.unavailable_pct}% unavailable in scenario`),
    }
  })
}
