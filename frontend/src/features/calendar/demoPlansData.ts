import farmFixture from "../../../../contracts/fixtures/get_farm.response.json"
import optimizeFixture from "../../../../contracts/fixtures/optimize.response.json"
import weatherFixture from "../../../../contracts/fixtures/get_weather.response.json"
import type { Crop, Farm, HarvestPlan, Resource, SavedPlanRecord, WeatherForecast } from "../../services/api"

export type DemoPlanPreset = {
  id: string
  strategy: string
  name: string
  tagline: string
  weatherRisks: string[]
  record: SavedPlanRecord
}

const demoFarm = farmFixture as Farm
const demoOpt = optimizeFixture as {
  plan: HarvestPlan
  explanation: SavedPlanRecord["explanation"]
  warnings: string[]
}
const demoWeather = weatherFixture as WeatherForecast

function buildPreset({
  id,
  strategy,
  name,
  tagline,
  cropIds,
  maxHarvestDay,
  workers,
  truckKgPerDay,
  storageCapacityKg,
  operatingBudgetPaise,
  weatherRisks,
  summary,
}: {
  id: string
  strategy: string
  name: string
  tagline: string
  cropIds: string[]
  maxHarvestDay?: string
  workers: number
  truckKgPerDay: number
  storageCapacityKg: number
  operatingBudgetPaise: number
  weatherRisks: string[]
  summary: string
}): DemoPlanPreset {
  const cropSet = new Set(cropIds)
  const crops: Crop[] = demoFarm.crops.filter(c => cropSet.has(c.id))
  const allocations = demoOpt.plan.allocations.filter(
    a => cropSet.has(a.crop_id) && (!maxHarvestDay || a.harvest_day <= maxHarvestDay),
  )
  const revenue = allocations.reduce((s, a) => s + a.revenue_paise, 0)
  const cost = allocations.reduce((s, a) => s + a.cost_paise, 0)
  const net = revenue - cost
  const days = [...new Set(allocations.map(a => a.harvest_day))].sort()
  const asOf = days[0] ?? demoWeather.as_of
  const through = days[days.length - 1] ?? demoWeather.as_of

  const resources: Resource = {
    workers,
    truck_kg_per_day: truckKgPerDay,
    storage: {
      capacity_kg: storageCapacityKg,
      cost_paise_per_kg_day: demoFarm.resources.storage.cost_paise_per_kg_day,
    },
    operating_budget_paise: operatingBudgetPaise,
  }

  const plan: HarvestPlan = {
    id,
    farm_id: demoFarm.id,
    status: "draft",
    allocations,
    totals: {
      revenue_paise: revenue,
      cost_paise: cost,
      net_paise: net,
    },
    source: "demo",
  }

  return {
    id,
    strategy,
    name,
    tagline,
    weatherRisks,
    record: {
      plan_id: id,
      farm_id: demoFarm.id,
      name,
      created_at: "2026-12-17T00:00:00+00:00",
      as_of: asOf,
      through,
      status: "draft",
      source: "demo",
      is_farmer_saved: false,
      strategy,
      crop_count: crops.length,
      crops,
      resources,
      operating_budget_paise: operatingBudgetPaise,
      totals: plan.totals,
      plan,
      explanation: {
        summary,
        reasons: [
          `${crops.length} crop lot(s) scheduled across ${allocations.length} allocation(s).`,
          ...weatherRisks,
        ],
        assumptions: ["Sample demonstration strategy based on Hooghly Demo Farm fixtures."],
        generator: "demo",
      },
      warnings: weatherRisks,
    },
  }
}

export const DEMO_PLAN_PRESETS: readonly DemoPlanPreset[] = [
  buildPreset({
    id: "demo-best-winter",
    strategy: "best_winter",
    name: "Best Winter Plan",
    tagline: "Full 6-crop winter schedule balancing market prices and capacity.",
    cropIds: ["potato", "strawberry", "cauliflower", "green-peas", "carrot", "tomato"],
    workers: 8,
    truckKgPerDay: 1000,
    storageCapacityKg: 800,
    operatingBudgetPaise: 3000000,
    weatherRisks: ["Moderate frost watch on 21 Dec (25% risk) for Strawberry & Tomato."],
    summary: "Sample Best Winter Plan covering all 6 winter crop lots across 3 regional markets.",
  }),
  buildPreset({
    id: "demo-low-budget",
    strategy: "low_budget",
    name: "Low Budget Plan",
    tagline: "Focuses on high-margin, lower-capital crops with half the operating budget.",
    cropIds: ["strawberry", "green-peas", "carrot"],
    workers: 4,
    truckKgPerDay: 600,
    storageCapacityKg: 400,
    operatingBudgetPaise: 1500000,
    weatherRisks: ["Strawberry requires early harvest before cold-night exposure."],
    summary: "Sample Low Budget Plan prioritizing Strawberry, Green peas, and Carrot.",
  }),
  buildPreset({
    id: "demo-max-profit",
    strategy: "max_profit",
    name: "Maximum Profit Plan",
    tagline: "Targets highest-grossing winter lots and peak mandi price windows.",
    cropIds: ["potato", "strawberry", "cauliflower", "tomato"],
    workers: 7,
    truckKgPerDay: 1000,
    storageCapacityKg: 800,
    operatingBudgetPaise: 2500000,
    weatherRisks: ["Higher exposure to frost on Tomato and Strawberry if delayed."],
    summary: "Sample Maximum Profit Plan focusing on top-revenue winter crops.",
  }),
  buildPreset({
    id: "demo-early-harvest",
    strategy: "early_harvest",
    name: "Early Harvest Plan",
    tagline: "Front-loads harvests on 20–23 Dec to clear sensitive crops early.",
    cropIds: ["potato", "strawberry", "cauliflower"],
    maxHarvestDay: "2026-12-23",
    workers: 6,
    truckKgPerDay: 900,
    storageCapacityKg: 400,
    operatingBudgetPaise: 1800000,
    weatherRisks: ["Avoids late-December cold spell by harvesting before 24 Dec."],
    summary: "Sample Early Harvest Plan completing dispatches by 23 Dec.",
  }),
  buildPreset({
    id: "demo-low-resource",
    strategy: "low_resource",
    name: "Low Resource Plan",
    tagline: "Operates with 4 workers and 600 kg/day transport capacity.",
    cropIds: ["strawberry", "green-peas", "carrot", "tomato"],
    workers: 4,
    truckKgPerDay: 600,
    storageCapacityKg: 400,
    operatingBudgetPaise: 1600000,
    weatherRisks: ["Limited daily labour may slow recovery if rain delays picking."],
    summary: "Sample Low Resource Plan sized for smaller labour and transport crews.",
  }),
  buildPreset({
    id: "demo-weather-safe",
    strategy: "weather_safe",
    name: "Weather-Safe Plan",
    tagline: "Prioritizes frost-resilient root and pod crops to reduce weather loss.",
    cropIds: ["potato", "green-peas", "carrot"],
    workers: 5,
    truckKgPerDay: 800,
    storageCapacityKg: 600,
    operatingBudgetPaise: 2000000,
    weatherRisks: ["Low frost sensitivity across Potato, Carrot, and Green peas."],
    summary: "Sample Weather-Safe Plan centered on cold-tolerant winter crops.",
  }),
  buildPreset({
    id: "demo-balanced",
    strategy: "balanced",
    name: "Balanced Harvest Plan",
    tagline: "Steady 4-crop mid-winter mix balancing returns, budget, and labour.",
    cropIds: ["potato", "cauliflower", "carrot", "tomato"],
    workers: 6,
    truckKgPerDay: 850,
    storageCapacityKg: 600,
    operatingBudgetPaise: 2200000,
    weatherRisks: ["Moderate frost risk (25%) on Tomato during mid-window."],
    summary: "Sample Balanced Harvest Plan spreading labour evenly across the week.",
  }),
]
