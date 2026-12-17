import assert from "node:assert/strict"
import test from "node:test"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import farmFixture from "../../../../contracts/fixtures/get_farm.response.json"
import optimizeFixture from "../../../../contracts/fixtures/optimize.response.json"
import weatherFixture from "../../../../contracts/fixtures/get_weather.response.json"
import type { components } from "../../types/api"
import { FarmDigitalTwin } from "./FarmDigitalTwin"
import { buildPlots, statuses, type FarmDigitalTwinProps } from "./plot-state"

type Schemas = components["schemas"]

const demoFarm = farmFixture as Schemas["Farm"]
const demoPlan = optimizeFixture.plan as Schemas["HarvestPlan"]
const demoWeather = weatherFixture as Schemas["WeatherForecast"]

test("buildPlots maps all six demonstration farm crops with schedule and weather context", () => {
  const plots = buildPlots({
    farm: demoFarm,
    asOf: demoWeather.as_of,
    plan: demoPlan,
    weather: demoWeather,
  })

  assert.equal(plots.length, 6)
  assert.deepEqual(
    plots.map(plot => plot.crop.name),
    ["Potato", "Strawberry", "Cauliflower", "Green peas", "Carrot", "Tomato"],
  )

  const byId = new Map(plots.map(plot => [plot.crop.id, plot]))
  assert.equal(byId.get("tomato")?.status, "harvest")
  assert.equal(byId.get("tomato")?.action, "Demo plan · harvest today")
  assert.equal(byId.get("potato")?.status, "approaching")
  assert.equal(byId.get("potato")?.action, "Demo plan · harvest 23 Dec 2026")
  assert.equal(byId.get("potato")?.maturity, null)
  assert.equal(byId.get("potato")?.vulnerability, "Crop vulnerability unassessed")
  assert.equal(byId.get("potato")?.weatherContext, "Farm forecast · up to 5% frost risk during the remaining window")
  assert.equal(byId.get("potato")?.demo, true)
})

test("buildPlots covers all status states and arbitrary live crops", () => {
  const liveFarm: Schemas["Farm"] = {
    ...demoFarm,
    id: "live-farm-1",
    name: "Nadia Growers",
    source: "live",
    crops: [
      { id: "c-healthy", name: "Cabbage", quantity_kg: 400, window_start: "2026-12-25", window_end: "2026-12-30", kg_per_worker_day: 120, source: "live" },
      { id: "c-approaching", name: "Radish", quantity_kg: 250, window_start: "2026-12-21", window_end: "2026-12-24", kg_per_worker_day: 100, source: "live" },
      { id: "c-harvest", name: "Spinach", quantity_kg: 180, window_start: "2026-12-19", window_end: "2026-12-22", kg_per_worker_day: 90, source: "live" },
      { id: "c-risk", name: "Tomato", quantity_kg: 500, window_start: "2026-12-19", window_end: "2026-12-24", kg_per_worker_day: 150, source: "live" },
      { id: "c-complete", name: "Tomato", quantity_kg: 300, window_start: "2026-12-19", window_end: "2026-12-24", kg_per_worker_day: 150, source: "live" },
      { id: "c-past", name: "Turnip", quantity_kg: 150, window_start: "2026-12-10", window_end: "2026-12-15", kg_per_worker_day: 100, source: "live" },
    ],
  }

  const livePlan: Schemas["HarvestPlan"] = {
    id: "plan-live",
    farm_id: "live-farm-1",
    status: "approved",
    source: "live",
    totals: { revenue_paise: 100000, cost_paise: 20000, net_paise: 80000 },
    allocations: [
      { crop_id: "c-harvest", market_id: "m0", harvest_day: "2026-12-19", sale_day: "2026-12-19", quantity_kg: 180, workers: 2, revenue_paise: 50000, cost_paise: 10000, net_paise: 40000 },
      { crop_id: "c-risk", market_id: "m0", harvest_day: "2026-12-19", sale_day: "2026-12-19", quantity_kg: 500, workers: 4, revenue_paise: 50000, cost_paise: 10000, net_paise: 40000 },
    ],
  }

  const plots = buildPlots({
    farm: liveFarm,
    asOf: "2026-12-19",
    plan: livePlan,
    observations: {
      "c-healthy": { source: "live", maturityPercent: 0 },
      "c-risk": {
        source: "live",
        maturityPercent: 92,
        weatherVulnerability: { label: "Frost-sensitive overnight", atRisk: true },
      },
      "c-complete": {
        source: "live",
        maturityPercent: 100,
        disposition: "stored",
      },
      "c-past": {
        source: "live",
        maturityPercent: 120,
      },
    },
  })

  const byId = new Map(plots.map(plot => [plot.crop.id, plot]))
  assert.equal(byId.get("c-healthy")?.status, "healthy")
  assert.equal(byId.get("c-healthy")?.maturity, 0)
  assert.equal(byId.get("c-approaching")?.status, "approaching")
  assert.equal(byId.get("c-harvest")?.status, "harvest")
  assert.equal(byId.get("c-harvest")?.action, "Approved plan · harvest today")
  assert.equal(byId.get("c-risk")?.status, "risk")
  assert.equal(byId.get("c-risk")?.vulnerability, "Frost-sensitive overnight")
  assert.equal(byId.get("c-complete")?.status, "complete")
  assert.equal(byId.get("c-complete")?.maturity, 100)
  assert.equal(byId.get("c-past")?.status, "unknown")
  assert.equal(byId.get("c-past")?.maturity, null)
  assert.equal(plots.every(plot => plot.demo === false), true)
})

test("buildPlots isolates mismatched farm IDs and distinguishes simulated events", () => {
  const events: Schemas["CrisisEvent"][] = [
    { kind: "frost", day: "2026-12-21", affected_crop_ids: ["strawberry"], unavailable_pct: 40 },
    { kind: "worker_shortage", day: "2026-12-20", affected_crop_ids: [], unavailable_pct: 75 },
    { kind: "heavy_rain", day: "2026-12-18", affected_crop_ids: [], unavailable_pct: 30 },
  ]

  const plots = buildPlots({
    farm: demoFarm,
    asOf: "2026-12-19",
    plan: { ...demoPlan, farm_id: "other-farm" },
    weather: { ...demoWeather, farm_id: "other-farm" },
    simulatedEvents: events,
  })

  const byId = new Map(plots.map(plot => [plot.crop.id, plot]))
  assert.equal(byId.get("tomato")?.status, "approaching")
  assert.equal(byId.get("tomato")?.weatherContext, null)
  assert.equal(byId.get("strawberry")?.simulatedWeather, true)
  assert.equal(byId.get("strawberry")?.status, "approaching")
  assert.equal(byId.get("strawberry")?.events.length, 2)
  assert.equal(byId.get("potato")?.simulatedWeather, false)
  assert.equal(byId.get("potato")?.events.length, 1)
  assert.equal(buildPlots({ farm: null, asOf: "2026-12-19" }).length, 0)
})

test("FarmDigitalTwin renders loading, empty, legend, schematic disclaimer, and simulated risk badge", () => {
  const loadingHtml = renderToStaticMarkup(createElement(FarmDigitalTwin, { farm: null, asOf: "2026-12-19", loading: true }))
  assert.match(loadingHtml, /aria-busy="true"/)
  assert.match(loadingHtml, /Loading farm plots/)

  const emptyFarmHtml = renderToStaticMarkup(createElement(FarmDigitalTwin, { farm: { ...demoFarm, crops: [] }, asOf: "2026-12-19" }))
  assert.match(emptyFarmHtml, /Add a crop lot to see it on the map/)

  const props: FarmDigitalTwinProps = {
    farm: demoFarm,
    asOf: demoWeather.as_of,
    plan: demoPlan,
    weather: demoWeather,
    simulatedEvents: [{ kind: "frost", day: "2026-12-21", affected_crop_ids: ["strawberry"], unavailable_pct: 40 }],
  }
  const mapHtml = renderToStaticMarkup(createElement(FarmDigitalTwin, props))
  assert.match(mapHtml, /Schematic plot layout\. Plot shapes and positions are illustrative\./)
  assert.match(mapHtml, /Plot status legend/)
  for (const label of Object.values(statuses)) {
    assert.ok(mapHtml.includes(label), `Expected legend status ${label}`)
  }
  assert.match(mapHtml, /Simulated weather risk/)
  assert.match(mapHtml, /2,000 kg/)
  assert.match(mapHtml, /Unmeasured/)
  assert.match(mapHtml, /Crop vulnerability unassessed/)
})
