import type { components } from "../types/api"

export type Farm = components["schemas"]["Farm"]
export type FarmInput = components["schemas"]["FarmInput"]
export type Crop = components["schemas"]["Crop"]
export type CropInput = components["schemas"]["CropInput"]
export type Resource = components["schemas"]["Resource"]
export type WeatherForecast = components["schemas"]["WeatherForecast"]
export type Markets = components["schemas"]["Markets"]
export type HarvestPlan = components["schemas"]["HarvestPlan"]
export type OptimizeRequest = components["schemas"]["OptimizeRequest"]
export type OptimizationResult = components["schemas"]["OptimizationResult"]
export type SimulateRequest = components["schemas"]["SimulateRequest"]
export type Simulation = components["schemas"]["Simulation"]
export type ReplanRequest = components["schemas"]["ReplanRequest"]
export type Health = components["schemas"]["Health"]
export type DataMode = "demo" | "live"
export type Snapshot = { farm: Farm; areaHa: number | null; pristine: boolean }

export class ApiError extends Error {
  status: number
  isTimeout: boolean
  isUnavailable: boolean
  constructor(message: string, opts: { status?: number; isTimeout?: boolean; isUnavailable?: boolean } = {}) {
    super(message)
    this.name = "ApiError"
    this.status = opts.status ?? 0
    this.isTimeout = Boolean(opts.isTimeout)
    this.isUnavailable = Boolean(opts.isUnavailable)
  }
}

export const API_BASE_URL =
  ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "").replace(/\/+$/, "") || "http://127.0.0.1:8000"
export const DEFAULT_TIMEOUT_MS = Number(import.meta.env.VITE_API_TIMEOUT_MS) || 10000

async function request<T>(path: string, init: RequestInit & { timeoutMs?: number } = {}): Promise<T> {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, headers, ...rest } = init
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...headers,
      },
    })
    if (!res.ok) {
      let detail = `Request failed (${res.status})`
      try {
        const body = (await res.json()) as { detail?: unknown }
        if (typeof body?.detail === "string") detail = body.detail
      } catch {
        // ignore non-JSON error bodies
      }
      throw new ApiError(detail, { status: res.status, isUnavailable: res.status === 503 || res.status === 501 })
    }
    return (await res.json()) as T
  } catch (err) {
    if (err instanceof ApiError) throw err
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(`Request timed out after ${timeoutMs}ms`, { isTimeout: true, isUnavailable: true })
    }
    throw new ApiError(err instanceof Error ? err.message : "Backend service unavailable", { isUnavailable: true })
  } finally {
    clearTimeout(timer)
  }
}

export const liveApi = {
  health: (timeoutMs?: number) => request<Health>("/api/v1/health", { timeoutMs }),
  getFarm: (farmId: string, timeoutMs?: number) => request<Farm>(`/api/v1/farms/${encodeURIComponent(farmId)}`, { timeoutMs }),
  createFarm: (body: FarmInput, timeoutMs?: number) => request<Farm>("/api/v1/farms", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  addCrop: (farmId: string, body: CropInput, timeoutMs?: number) => request<Crop>(`/api/v1/farms/${encodeURIComponent(farmId)}/crops`, { method: "POST", body: JSON.stringify(body), timeoutMs }),
  replaceCrop: (farmId: string, cropId: string, body: CropInput, timeoutMs?: number) => request<Crop>(`/api/v1/farms/${encodeURIComponent(farmId)}/crops/${encodeURIComponent(cropId)}`, { method: "PUT", body: JSON.stringify(body), timeoutMs }),
  deleteCrop: (farmId: string, cropId: string, timeoutMs?: number) => request<Farm>(`/api/v1/farms/${encodeURIComponent(farmId)}/crops/${encodeURIComponent(cropId)}`, { method: "DELETE", timeoutMs }),
  getResources: (farmId: string, timeoutMs?: number) => request<Resource>(`/api/v1/farms/${encodeURIComponent(farmId)}/resources`, { timeoutMs }),
  replaceResources: (farmId: string, body: Resource, timeoutMs?: number) => request<Resource>(`/api/v1/farms/${encodeURIComponent(farmId)}/resources`, { method: "PUT", body: JSON.stringify(body), timeoutMs }),
  getWeather: (farmId: string, timeoutMs?: number) => request<WeatherForecast>(`/api/v1/weather/${encodeURIComponent(farmId)}`, { timeoutMs }),
  getMarkets: (farmId: string, timeoutMs?: number) => request<Markets>(`/api/v1/markets/${encodeURIComponent(farmId)}`, { timeoutMs }),
  optimize: (body: OptimizeRequest, timeoutMs?: number) => request<OptimizationResult>("/api/v1/optimize", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  simulate: (body: SimulateRequest, timeoutMs?: number) => request<Simulation>("/api/v1/simulate", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  replan: (body: ReplanRequest, timeoutMs?: number) => request<OptimizationResult>("/api/v1/crisis/replan", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  getPlan: (planId: string, timeoutMs?: number) => request<HarvestPlan>(`/api/v1/plans/${encodeURIComponent(planId)}`, { timeoutMs }),
  approvePlan: (planId: string, farmId: string, timeoutMs?: number) => request<HarvestPlan>(`/api/v1/plans/${encodeURIComponent(planId)}/approve`, { method: "POST", body: JSON.stringify({ farm_id: farmId }), timeoutMs }),
}
export interface FarmService {
  preview(): Promise<Farm>
  load(): Promise<Snapshot | null>
  save(snapshot: Snapshot): Promise<Snapshot>
  demo(): Promise<Snapshot>
  intelligence(): Promise<{ plan: components["schemas"]["HarvestPlan"]; result: components["schemas"]["OptimizationResult"]; weather: components["schemas"]["WeatherForecast"]; markets: components["schemas"]["Markets"] }>
}
const key = "harvestclock.frontend.v1"
const DEMO_FARM_ID = "wb-01"
const DEMO_PLAN_ID = "plan-1"
const clone = <T,>(value: T): T => structuredClone(value)
// Area is local metadata, deliberately excluded from the shared Farm DTO.
export const api: FarmService = {
  async preview() { return liveApi.getFarm(DEMO_FARM_ID) },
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
    const farm = await liveApi.getFarm(DEMO_FARM_ID)
    return this.save({ farm, areaHa: null, pristine: true })
  },
  async intelligence() {
    const [weather, markets, plan] = await Promise.all([
      liveApi.getWeather(DEMO_FARM_ID),
      liveApi.getMarkets(DEMO_FARM_ID),
      liveApi.getPlan(DEMO_PLAN_ID),
    ])
    const result: OptimizationResult = {
      plan,
      explanation: {
        generator: "demo",
        summary: "Seeded demonstration harvest plan loaded from the backend repository.",
        reasons: [`Plan ${plan.id} covers ${plan.allocations.length} harvest-to-market allocations.`],
        assumptions: ["Demo weather and market fixtures are served by the backend."],
      },
      warnings: [],
    }
    return { plan, result, weather, markets }
  },
}
export const money = (paise: number) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(paise / 100)
export const dateLabel = (value: string) => new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" }).format(new Date(value + "T00:00:00+05:30"))
