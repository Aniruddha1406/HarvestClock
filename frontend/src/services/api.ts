import type { WasteEntry, WasteInput, WasteOutcome, WasteSplitActuals, WasteSplitPlan } from "./waste"
import type { components } from "../types/api"
import farmFixture from "../../../contracts/fixtures/get_farm.response.json"
import planFixture from "../../../contracts/fixtures/optimize.response.json"
import weatherFixture from "../../../contracts/fixtures/get_weather.response.json"
import marketFixture from "../../../contracts/fixtures/get_markets.response.json"

export type Farm = components["schemas"]["Farm"]
export type FarmInput = components["schemas"]["FarmInput"]
export type Crop = components["schemas"]["Crop"]
export type CropInput = components["schemas"]["CropInput"]
export type ReplanRequest = components["schemas"]["ReplanRequest"]
export type Resource = components["schemas"]["Resource"]
export type WeatherForecast = components["schemas"]["WeatherForecast"]
export type Markets = components["schemas"]["Markets"]
export type HarvestPlan = components["schemas"]["HarvestPlan"]
export type OptimizeRequest = components["schemas"]["OptimizeRequest"]
export type OptimizationResult = components["schemas"]["OptimizationResult"]
export type SimulateRequest = components["schemas"]["SimulateRequest"]
export type Simulation = components["schemas"]["Simulation"]
export type AIExplanation = components["schemas"]["AIExplanation"]
export type ChatRequest = components["schemas"]["ChatRequest"]
export type FarmAdvisory = {
  id: string
  category: "weather" | "spray" | "composting" | "harvest"
  severity: "alert" | "caution" | "tip"
  title: string
  detail: string
  crop_ids: string[]
}
export type FarmAdvisoriesResponse = {
  farm_id: string
  as_of: string
  weather_summary: string
  advisories: FarmAdvisory[]
}
export type Returns = components["schemas"]["Returns"]
export type Health = components["schemas"]["Health"]
export type DataMode = "demo" | "live"
export type Snapshot = { farm: Farm; areaHa: number | null; pristine: boolean }
export type SavedPlanRecord = {
  plan_id: string
  farm_id: string
  name: string
  created_at: string
  as_of: string
  through: string
  status: HarvestPlan["status"]
  source: HarvestPlan["source"]
  is_farmer_saved?: boolean
  strategy?: string
  crop_count: number
  crops: Crop[]
  resources: Resource
  operating_budget_paise: number
  totals: Returns
  plan: HarvestPlan
  explanation: AIExplanation
  warnings: string[]
}
export type GeneratePlanRequest = {
  farm_id: string
  as_of: string
  through: string
  name?: string
  strategy?: string
  crop_ids?: string[]
  workers?: number
  truck_kg_per_day?: number
  storage_capacity_kg?: number
  operating_budget_paise?: number
}
export type GeneratePlanResponse = {
  duplicate: boolean
  saved_plan?: SavedPlanRecord
  existing_plan?: SavedPlanRecord
  result: OptimizationResult
  message?: string
}
export type CarryoverRequest = {
  farm_id: string
  day: string
  actual_harvest_kg: Record<string, number>
  through?: string
}
export type CarryoverResponse = {
  saved_plan: SavedPlanRecord
  result: OptimizationResult
  rescheduled_kg: Record<string, number>
}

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
  ((import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "").replace(/\/+$/, "").replace(/\/api\/v1$/, "") || "http://localhost:8000"
export const DEFAULT_TIMEOUT_MS = Number(import.meta.env.VITE_API_TIMEOUT_MS) || 10000

async function sendRequest<T>(path: string, init: RequestInit & { timeoutMs?: number } = {}): Promise<T> {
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
        else if (Array.isArray(body?.detail)) {
          detail = body.detail.map(issue => `${issue.loc?.slice(1).join(".") || "Input"}: ${issue.msg}`).join(" · ")
        }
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

export type Account = { id: string; email: string }
type AccessSession = { access_token: string; user: Account }
let session: AccessSession | null = null
let refreshPending: Promise<AccessSession | null> | null = null
const listeners = new Set<() => void>()

function setSession(next: AccessSession | null) {
  const previousUser = session?.user
  session = next && { ...next, user: previousUser?.id === next.user.id ? previousUser : next.user }
  if (previousUser !== session?.user) listeners.forEach(listener => listener())
}

function sessionRequest<T>(action: string, body?: object) {
  return sendRequest<T>(`/api/v1/auth/${action}`, {
    method: "POST",
    credentials: "include",
    headers: { "X-HarvestClock-CSRF": "1" },
    body: body && JSON.stringify(body),
  })
}

function withSessionLock<T>(operation: () => Promise<T>) {
  return navigator.locks ? navigator.locks.request("harvestclock-session", operation) : operation()
}

function refreshSession() {
  if (!refreshPending) {
    const original = session
    const request = withSessionLock(() => sessionRequest<AccessSession>("refresh"))
    refreshPending = request.then(next => {
      if (session === original) setSession(next)
      return session
    }).catch(error => {
      if (error instanceof ApiError && error.status === 401) {
        if (session === original) setSession(null)
        return session
      }
      throw error
    }).finally(() => { refreshPending = null })
  }
  return refreshPending
}

export const auth = {
  account: () => session?.user ?? null,
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  },
  restore: refreshSession,
  async signIn(action: "login" | "register", body: { email: string; password: string }) {
    if (refreshPending) await refreshPending.catch(() => null)
    setSession(await withSessionLock(() => sessionRequest<AccessSession>(action, body)))
  },
  async signOut() {
    if (refreshPending) await refreshPending.catch(() => null)
    await withSessionLock(() => sessionRequest("logout"))
    setSession(null)
  },
}

async function request<T>(path: string, init: RequestInit & { timeoutMs?: number } = {}): Promise<T> {
  const original = session
  if (!original) throw new ApiError("Sign in to continue.", { status: 401 })
  const send = (accessToken: string) => sendRequest<T>(path, {
    ...init,
    credentials: "omit",
    headers: { ...init.headers, Authorization: `Bearer ${accessToken}` },
  })
  try {
    return await send(original.access_token)
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || session?.user.id !== original.user.id) throw error
    const renewed = session !== original ? session : await refreshSession()
    if (renewed?.user.id !== original.user.id) throw error
    return send(renewed.access_token)
  }
}

const farmPath = (id: string) => `/api/v1/farms/${encodeURIComponent(id)}`
const planPath = (id: string) => `/api/v1/plans/${encodeURIComponent(id)}`
const write = (method: "POST" | "PUT", body: object, timeoutMs?: number) =>
  ({ method, body: JSON.stringify(body), timeoutMs })

export function cropInput(crop: Crop, source: Crop["source"]): CropInput {
  return {
    name: crop.name, quantity_kg: crop.quantity_kg, window_start: crop.window_start,
    window_end: crop.window_end, kg_per_worker_day: crop.kg_per_worker_day, source,
  }
}

export const liveApi = {
  listFarms: () => request<Farm[]>("/api/v1/farms"),
  getWasteMarketQuotes: (farmId: string) =>
    request<Markets>(farmPath(farmId) + "/waste/market-quotes", { timeoutMs: 45000 }),
  saveWasteSplit: (farmId: string, id: string, plan: WasteSplitPlan) =>
    request<WasteEntry>(farmPath(farmId) + "/waste/" + encodeURIComponent(id) + "/split", write("PUT", plan)),
  confirmWasteSplit: (farmId: string, id: string, actuals: WasteSplitActuals) =>
    request<WasteEntry>(farmPath(farmId) + "/waste/" + encodeURIComponent(id) + "/split/actuals", write("PUT", actuals)),
  explainWaste: (farmId: string, id: string) => request<{ summary: string; provider: "rules" | "bedrock" }>(
    farmPath(farmId) + "/waste/" + encodeURIComponent(id) + "/advice", write("POST", {}, 30000)),
  updateWasteCondition: (farmId: string, id: string, details: Pick<WasteInput, "condition" | "notes">) =>
    request<WasteEntry>(farmPath(farmId) + "/waste/" + encodeURIComponent(id) + "/condition", write("PUT", details)),
  listWaste: (farmId: string) => request<WasteEntry[]>(farmPath(farmId) + "/waste"),
  createWaste: (farmId: string, input: WasteInput) =>
    request<WasteEntry>(farmPath(farmId) + "/waste", write("POST", input)),
  updateWaste: (farmId: string, id: string, outcome: WasteOutcome) =>
    request<WasteEntry>(farmPath(farmId) + "/waste/" + encodeURIComponent(id) + "/outcome", write("PUT", { outcome })),
  getResources: (id: string, timeoutMs?: number) => request<Resource>(farmPath(id) + "/resources", { timeoutMs }),
  replaceResources: (id: string, body: Resource) => request<Resource>(farmPath(id) + "/resources", write("PUT", body)),
  addCrop: (id: string, body: CropInput) => request<Crop>(farmPath(id) + "/crops", write("POST", body)),
  replaceCrop: (id: string, cropId: string, body: CropInput) =>
    request<Crop>(farmPath(id) + "/crops/" + encodeURIComponent(cropId), write("PUT", body)),
  deleteCrop: (id: string, cropId: string) =>
    request<Farm>(farmPath(id) + "/crops/" + encodeURIComponent(cropId), { method: "DELETE" }),
  generatePlan: (body: GeneratePlanRequest, timeoutMs = 45000) =>
    request<GeneratePlanResponse>("/api/plans/generate?markets_live=true", write("POST", body, timeoutMs)),
  listPlans: (farmId: string) =>
    request<{ farm_id: string; plans: SavedPlanRecord[] }>(`/api/plans?farm_id=${encodeURIComponent(farmId)}`),
  getPlanDetail: (id: string, farmId?: string) => {
    const query = farmId ? `?farm_id=${encodeURIComponent(farmId)}` : ""
    return request<SavedPlanRecord>(`/api/plans/${encodeURIComponent(id)}${query}`)
  },
  getPlan: (id: string, farmId?: string) => {
    const query = farmId ? `?farm_id=${encodeURIComponent(farmId)}` : ""
    return request<HarvestPlan>(planPath(id) + query)
  },
  approvePlan: (id: string, farmId: string) => request<HarvestPlan>(planPath(id) + "/approve", write("POST", { farm_id: farmId })),
  deletePlan: (id: string, farmId: string) =>
    request<{ deleted: boolean; plan_id: string }>(`/api/v1/plans/${encodeURIComponent(id)}?farm_id=${encodeURIComponent(farmId)}`, { method: "DELETE" }),
  carryoverPlan: (id: string, body: CarryoverRequest, timeoutMs = 45000) =>
    request<CarryoverResponse>(`/api/plans/${encodeURIComponent(id)}/carryover?markets_live=true`, write("POST", body, timeoutMs)),
  replan: (body: ReplanRequest) => request<OptimizationResult>("/api/v1/crisis/replan?markets_live=true", write("POST", body, 45000)),
  health: (timeoutMs?: number) => request<Health>("/api/v1/health", { timeoutMs }),
  getFarm: (farmId: string, timeoutMs?: number) => request<Farm>(`/api/v1/farms/${encodeURIComponent(farmId)}`, { timeoutMs }),
  createFarm: (body: FarmInput, timeoutMs?: number) => request<Farm>("/api/v1/farms", { method: "POST", body: JSON.stringify(body), timeoutMs }),
  getWeather: (farmId: string, opts?: { timeoutMs?: number; latitude?: number; longitude?: number }) => {
    const params = new URLSearchParams({ location_live: "true" })
    if (opts?.latitude !== undefined && opts?.longitude !== undefined) {
      params.set("latitude", String(opts.latitude))
      params.set("longitude", String(opts.longitude))
    }
    return request<WeatherForecast>(`/api/v1/weather/${encodeURIComponent(farmId)}?${params.toString()}`, { timeoutMs: opts?.timeoutMs })
  },
  getAdvisories: (farmId: string, opts?: { timeoutMs?: number; latitude?: number; longitude?: number }) => {
    const params = new URLSearchParams()
    if (opts?.latitude !== undefined && opts?.longitude !== undefined) {
      params.set("latitude", String(opts.latitude))
      params.set("longitude", String(opts.longitude))
    }
    const qs = params.toString()
    return request<FarmAdvisoriesResponse>(`/api/v1/advisories/${encodeURIComponent(farmId)}${qs ? `?${qs}` : ""}`, { timeoutMs: opts?.timeoutMs })
  },
  chat: (body: ChatRequest, timeoutMs = 30000) => request<AIExplanation>("/api/v1/assistant/chat", write("POST", body, timeoutMs)),
  getMarkets: (farmId: string, timeoutMs?: number) => request<Markets>(`/api/v1/markets/${encodeURIComponent(farmId)}?markets_live=true`, { timeoutMs }),
  optimize: (body: OptimizeRequest, timeoutMs = 45000) => request<OptimizationResult>("/api/v1/optimize?markets_live=true", write("POST", body, timeoutMs)),
  simulate: (body: SimulateRequest, timeoutMs = 60000) => request<Simulation>("/api/v1/simulate?markets_live=true", write("POST", body, timeoutMs)),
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
