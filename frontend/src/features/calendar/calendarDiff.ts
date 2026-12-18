import type { HarvestPlan } from "../../services/api"
import type { Allocation, CalendarDay, Farm, OptimizationResult, WeatherForecast } from "./calendarModel"
import { buildCalendarDays } from "./calendarModel"

export type ActivityChangeStatus = "completed" | "unchanged" | "moved" | "cancelled" | "added"

export type DiffedActivity = {
  key: string
  status: ActivityChangeStatus
  cropId: string
  marketId: string
  original?: Allocation
  revised?: Allocation
}

export type CropLossItem = {
  cropId: string
  cropName: string
  totalKg: number
  originalScheduledKg: number
  revisedScheduledKg: number
  originalUnscheduledKg: number
  revisedUnscheduledKg: number
  lossAvoidedKg: number
  originalNetPaise: number
  revisedNetPaise: number
  netDeltaPaise: number
}

export type DayComparisonRow = {
  date: string
  originalWorkers: number
  revisedWorkers: number
  originalTruckKg: number
  revisedTruckKg: number
  originalStorageKg: number
  revisedStorageKg: number
  originalNetPaise: number
  revisedNetPaise: number
  originalDay?: CalendarDay
  revisedDay?: CalendarDay
}

export type CrisisComparisonData = {
  activities: DiffedActivity[]
  cropLosses: CropLossItem[]
  dayRows: DayComparisonRow[]
  netBeforePaise: number
  netAfterPaise: number
  netDeltaPaise: number
}

function exactKey(a: Allocation): string {
  return `${a.crop_id}|${a.market_id}|${a.harvest_day}|${a.sale_day}|${a.quantity_kg}`
}

export function diffAllocations(
  originalPlan: HarvestPlan,
  revisedPlan: HarvestPlan,
  asOf: string,
): DiffedActivity[] {
  const results: DiffedActivity[] = []
  const origRemaining: Allocation[] = []
  const revRemaining: Allocation[] = []

  // Completed activities (sale_day < asOf) remain visually unchanged.
  const revExactPool = new Map<string, number[]>()
  revisedPlan.allocations.forEach((a, idx) => {
    const k = exactKey(a)
    const list = revExactPool.get(k) ?? []
    list.push(idx)
    revExactPool.set(k, list)
  })
  const matchedRev = new Set<number>()

  originalPlan.allocations.forEach((orig, idx) => {
    const isCompleted = orig.sale_day < asOf
    const k = exactKey(orig)
    const pool = revExactPool.get(k)
    if (pool && pool.length > 0) {
      const revIdx = pool.shift()!
      matchedRev.add(revIdx)
      results.push({
        key: `${isCompleted ? "completed" : "unchanged"}-${k}-${idx}`,
        status: isCompleted ? "completed" : "unchanged",
        cropId: orig.crop_id,
        marketId: orig.market_id,
        original: orig,
        revised: revisedPlan.allocations[revIdx],
      })
    } else if (isCompleted) {
      results.push({
        key: `completed-${k}-${idx}`,
        status: "completed",
        cropId: orig.crop_id,
        marketId: orig.market_id,
        original: orig,
        revised: orig,
      })
    } else {
      origRemaining.push(orig)
    }
  })

  revisedPlan.allocations.forEach((rev, idx) => {
    if (!matchedRev.has(idx) && rev.sale_day >= asOf) {
      revRemaining.push(rev)
    }
  })

  // Pair remaining allocations with same crop_id + market_id as "moved"
  const revUsed = new Set<number>()
  origRemaining.forEach((orig, oIdx) => {
    const rIdx = revRemaining.findIndex(
      (rev, idx) => !revUsed.has(idx) && rev.crop_id === orig.crop_id && rev.market_id === orig.market_id,
    )
    if (rIdx !== -1) {
      revUsed.add(rIdx)
      const rev = revRemaining[rIdx]
      results.push({
        key: `moved-${orig.crop_id}-${orig.market_id}-${oIdx}`,
        status: "moved",
        cropId: orig.crop_id,
        marketId: orig.market_id,
        original: orig,
        revised: rev,
      })
    } else {
      results.push({
        key: `cancelled-${orig.crop_id}-${orig.market_id}-${oIdx}`,
        status: "cancelled",
        cropId: orig.crop_id,
        marketId: orig.market_id,
        original: orig,
      })
    }
  })

  revRemaining.forEach((rev, idx) => {
    if (!revUsed.has(idx)) {
      results.push({
        key: `added-${rev.crop_id}-${rev.market_id}-${idx}`,
        status: "added",
        cropId: rev.crop_id,
        marketId: rev.market_id,
        revised: rev,
      })
    }
  })

  return results
}

export function buildCrisisComparison(
  originalResult: OptimizationResult,
  revisedResult: OptimizationResult,
  farm: Farm,
  weather: WeatherForecast | undefined,
  asOf: string,
  daysCount: 7 | 14 = 7,
): CrisisComparisonData {
  const originalDays = buildCalendarDays(originalResult, farm, weather, asOf, daysCount)
  const revisedDays = buildCalendarDays(revisedResult, farm, weather, asOf, daysCount)

  const dayRows: DayComparisonRow[] = originalDays.map((origDay, i) => {
    const revDay = revisedDays[i]
    return {
      date: origDay.date,
      originalWorkers: origDay.workers,
      revisedWorkers: revDay?.workers ?? 0,
      originalTruckKg: origDay.truckKg,
      revisedTruckKg: revDay?.truckKg ?? 0,
      originalStorageKg: origDay.storageKg,
      revisedStorageKg: revDay?.storageKg ?? 0,
      originalNetPaise: origDay.netPaise,
      revisedNetPaise: revDay?.netPaise ?? 0,
      originalDay: origDay,
      revisedDay: revDay,
    }
  })

  const cropLosses: CropLossItem[] = farm.crops.map(crop => {
    const origRows = originalResult.plan.allocations.filter(a => a.crop_id === crop.id)
    const revRows = revisedResult.plan.allocations.filter(a => a.crop_id === crop.id)
    const originalScheduledKg = origRows.reduce((s, a) => s + a.quantity_kg, 0)
    const revisedScheduledKg = revRows.reduce((s, a) => s + a.quantity_kg, 0)
    const originalUnscheduledKg = Math.max(0, crop.quantity_kg - originalScheduledKg)
    const revisedUnscheduledKg = Math.max(0, crop.quantity_kg - revisedScheduledKg)
    const originalNetPaise = origRows.reduce((s, a) => s + a.net_paise, 0)
    const revisedNetPaise = revRows.reduce((s, a) => s + a.net_paise, 0)

    return {
      cropId: crop.id,
      cropName: crop.name,
      totalKg: crop.quantity_kg,
      originalScheduledKg,
      revisedScheduledKg,
      originalUnscheduledKg,
      revisedUnscheduledKg,
      lossAvoidedKg: Math.max(0, originalUnscheduledKg - revisedUnscheduledKg),
      originalNetPaise,
      revisedNetPaise,
      netDeltaPaise: revisedNetPaise - originalNetPaise,
    }
  })

  const netBeforePaise = originalResult.plan.totals.net_paise
  const netAfterPaise = revisedResult.plan.totals.net_paise

  return {
    activities: diffAllocations(originalResult.plan, revisedResult.plan, asOf),
    cropLosses,
    dayRows,
    netBeforePaise,
    netAfterPaise,
    netDeltaPaise: netAfterPaise - netBeforePaise,
  }
}
