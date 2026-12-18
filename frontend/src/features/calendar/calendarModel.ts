import type { components } from "../../types/api"

export type OptimizationResult = components["schemas"]["OptimizationResult"]
export type Farm = components["schemas"]["Farm"]
export type Markets = components["schemas"]["Markets"]
export type WeatherForecast = components["schemas"]["WeatherForecast"]
export type Allocation = components["schemas"]["Allocation"]

export type WorkerCropBreakdown = {
  cropId: string
  cropName: string
  workers: number
  totalKg: number
  kgPerWorker: number
  rateKgPerWorkerDay: number
}

export type CropDayReturn = {
  cropId: string
  cropName: string
  soldKg: number
  harvestedForLaterKg: number
  laterSaleDay: string | null
  ratePaisePerKg: number | null
  netPaise: number
  shareOfTotalPct: number
}

export type CalendarDay = {
  date: string
  allocations: Allocation[]
  harvestedKg: number
  soldKg: number
  workers: number
  idleWorkers: number
  workerBreakdown: WorkerCropBreakdown[]
  cropReturns: CropDayReturn[]
  totalReturnSharePct: number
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

export const formatRatePerKg = (paisePerKg: number) => {
  const inr = paisePerKg / 100
  const fractionDigits = Math.abs(inr - Math.round(inr)) >= 0.05 ? 2 : 0
  return `₹${new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(inr)}/kg`
}

export function buildCalendarDays(
  result: OptimizationResult,
  farm: Farm,
  weather?: WeatherForecast,
  start = weather?.as_of ?? result.explanation.assumptions[0]?.match(/\d{4}-\d{2}-\d{2}/)?.[0] ??
    result.plan.allocations.map(a => a.harvest_day).sort()[0] ?? new Date().toISOString().slice(0, 10),
  count = 14,
  markets?: Markets,
): CalendarDay[] {
  const resources = farm.resources
  const cropsById = new Map(farm.crops.map(crop => [crop.id, crop]))
  const weatherByDate = new Map(weather?.days.map(day => [day.day, day]) ?? [])
  const totalPlanNetPaise =
    result.plan.totals.net_paise ||
    result.plan.allocations.reduce((sum, item) => sum + item.net_paise, 0)
  const marketRateByCropDay = new Map<string, number>()
  for (const mkt of markets?.markets ?? []) {
    for (const q of mkt.quotes) {
      const k = `${q.crop_id}::${q.day}`
      const prev = marketRateByCropDay.get(k) ?? 0
      if (q.price_paise_per_kg > prev) marketRateByCropDay.set(k, q.price_paise_per_kg)
    }
  }
  return Array.from({ length: count }, (_, offset) => {
    const date = addDays(start, offset)
    const harvesting = result.plan.allocations.filter(item => item.harvest_day === date)
    const selling = result.plan.allocations.filter(item => item.sale_day === date)
    const held = result.plan.allocations.filter(item => item.harvest_day <= date && item.sale_day > date)
    const harvestedKg = harvesting.reduce((sum, item) => sum + item.quantity_kg, 0)
    const soldKg = selling.reduce((sum, item) => sum + item.quantity_kg, 0)

    const byCrop = new Map<string, { totalKg: number; rawWorkers: number }>()
    for (const item of harvesting) {
      const entry = byCrop.get(item.crop_id) ?? { totalKg: 0, rawWorkers: 0 }
      entry.totalKg += item.quantity_kg
      entry.rawWorkers += item.workers
      byCrop.set(item.crop_id, entry)
    }
    const workerBreakdown: WorkerCropBreakdown[] = [...byCrop.entries()].map(([cropId, entry]) => {
      const crop = cropsById.get(cropId)
      const rate = crop?.kg_per_worker_day ?? 0
      const cropWorkers = rate > 0
        ? Math.max(1, Math.ceil(entry.totalKg / rate))
        : entry.rawWorkers
      return {
        cropId,
        cropName: crop?.name ?? cropId,
        workers: cropWorkers,
        totalKg: entry.totalKg,
        kgPerWorker: Math.round(entry.totalKg / Math.max(1, cropWorkers)),
        rateKgPerWorkerDay: rate,
      }
    })

    const workers = workerBreakdown.reduce((sum, item) => sum + item.workers, 0)
    const idleWorkers = Math.max(0, resources.workers - workers)
    const conflicts: string[] = []
    if (workers > resources.workers) conflicts.push(`Worker demand ${workers} exceeds ${resources.workers} available`)
    if (soldKg > resources.truck_kg_per_day) conflicts.push(`Dispatch ${soldKg} kg exceeds ${resources.truck_kg_per_day} kg truck capacity`)
    const storageKg = held.reduce((sum, item) => sum + item.quantity_kg, 0)
    if (storageKg > resources.storage.capacity_kg) conflicts.push(`Stored ${storageKg} kg exceeds ${resources.storage.capacity_kg} kg capacity`)
    const netPaise = selling.reduce((sum, item) => sum + item.net_paise, 0)
    const totalReturnSharePct =
      totalPlanNetPaise > 0 ? Math.round((netPaise / totalPlanNetPaise) * 1000) / 10 : 0

    const returnMap = new Map<
      string,
      { soldKg: number; revenuePaise: number; netPaise: number; harvestedForLaterKg: number; laterSaleDay: string | null; estSaleRate: number | null }
    >()
    for (const item of selling) {
      const cur = returnMap.get(item.crop_id) ?? {
        soldKg: 0,
        revenuePaise: 0,
        netPaise: 0,
        harvestedForLaterKg: 0,
        laterSaleDay: null,
        estSaleRate: null,
      }
      cur.soldKg += item.quantity_kg
      cur.revenuePaise += item.revenue_paise
      cur.netPaise += item.net_paise
      returnMap.set(item.crop_id, cur)
    }
    for (const item of harvesting) {
      if (item.sale_day <= date) continue
      const cur = returnMap.get(item.crop_id) ?? {
        soldKg: 0,
        revenuePaise: 0,
        netPaise: 0,
        harvestedForLaterKg: 0,
        laterSaleDay: null,
        estSaleRate: null,
      }
      cur.harvestedForLaterKg += item.quantity_kg
      cur.laterSaleDay = cur.laterSaleDay && cur.laterSaleDay > item.sale_day ? cur.laterSaleDay : item.sale_day
      if (item.quantity_kg > 0) {
        cur.estSaleRate = Math.round(item.revenue_paise / item.quantity_kg)
      }
      returnMap.set(item.crop_id, cur)
    }
    const cropReturns: CropDayReturn[] = [...returnMap.entries()].map(([cropId, entry]) => {
      const quoteRate = marketRateByCropDay.get(`${cropId}::${date}`) ?? null
      const realizedRate =
        entry.soldKg > 0 ? Math.round(entry.revenuePaise / entry.soldKg) : (quoteRate ?? entry.estSaleRate)
      return {
        cropId,
        cropName: cropsById.get(cropId)?.name ?? cropId,
        soldKg: entry.soldKg,
        harvestedForLaterKg: entry.harvestedForLaterKg,
        laterSaleDay: entry.laterSaleDay,
        ratePaisePerKg: realizedRate,
        netPaise: entry.netPaise,
        shareOfTotalPct:
          totalPlanNetPaise > 0 ? Math.round((entry.netPaise / totalPlanNetPaise) * 1000) / 10 : 0,
      }
    })

    return {
      date,
      allocations: result.plan.allocations.filter(item => item.harvest_day === date || item.sale_day === date),
      harvestedKg,
      soldKg,
      workers,
      idleWorkers,
      workerBreakdown,
      cropReturns,
      totalReturnSharePct,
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
