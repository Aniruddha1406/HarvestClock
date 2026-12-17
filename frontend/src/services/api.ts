import type { components } from "../types/api"
import farmFixture from "../../../contracts/fixtures/get_farm.response.json"
import planFixture from "../../../contracts/fixtures/optimize.response.json"
import weatherFixture from "../../../contracts/fixtures/get_weather.response.json"
import marketFixture from "../../../contracts/fixtures/get_markets.response.json"

export type Farm = components["schemas"]["Farm"]
export type FarmInput = components["schemas"]["FarmInput"]
export type Crop = components["schemas"]["Crop"]
export type Resource = components["schemas"]["Resource"]
export type WeatherForecast = components["schemas"]["WeatherForecast"]
export type Markets = components["schemas"]["Markets"]
export type HarvestPlan = components["schemas"]["HarvestPlan"]
export type OptimizeRequest = components["schemas"]["OptimizeRequest"]
export type OptimizationResult = components["schemas"]["OptimizationResult"]
export type SimulateRequest = components["schemas"]["SimulateRequest"]
export type Simulation = components["schemas"]["Simulation"]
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
  getWeather: (farmId: string, timeoutMs?: number) => request<WeatherForecast>(`/api/v1/weather/${encodeURIComponent(farmId)}`, { timeoutMs }),
  getMarkets: (farmId: string, timeoutMs?: number) => request<Markets>(`/api/v1/markets/${encodeURIComponent(farmId)}`, { timeoutMs }),
  optimize: (body: OptimizeRequest, timeoutMs?: number) => request<OptimizationResult>("/api/v1/optimize", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  simulate: (body: SimulateRequest, timeoutMs?: number) => request<Simulation>("/api/v1/simulate", { method: "POST", body: JSON.stringify(body), timeoutMs }),
}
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
