import type { components } from "../../types/api"
import { API_BASE_URL } from "../../services/api"

export type Simulation = components["schemas"]["Simulation"]
export type SimulationRequest = components["schemas"]["SimulateRequest"]

export async function runSimulation(request: SimulationRequest, signal: AbortSignal): Promise<Simulation> {
  const response = await fetch(API_BASE_URL + "/api/v1/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  })
  if (!response.ok) {
    let detail = ""
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body?.detail === "string") detail = body.detail
    } catch {
      // ignore non-JSON error bodies
    }
    if (detail) throw new Error(detail)
    if (response.status === 501) throw new Error("The simulation service is awaiting backend integration.")
    if (response.status === 404) throw new Error("This farm or crop is unavailable on the server. Local farm data needs to be synchronized.")
    if (response.status === 409) throw new Error("The backend could not produce this comparison within the supplied constraints.")
    if (response.status === 422) throw new Error("Please check the crop, market, dates, or enter an Expected mandi price (₹/kg).")
    throw new Error("Simulation request failed. Please try again.")
  }
  const result: Simulation = await response.json()
  for (const key of ["harvest_now", "wait", "store"] as const) {
    const item = result[key]
    const valid = item?.status === "feasible"
      ? [item.revenue_paise, item.cost_paise, item.net_paise].every(Number.isSafeInteger)
      : item?.status === "infeasible" && Boolean(item.reason)
    if (!valid) {
      throw new Error("The backend returned an incomplete comparison.")
    }
  }
  if (Object.entries(request).some(([key, value]) => value !== undefined && result.request?.[key as keyof SimulationRequest] !== value)) {
    throw new Error("The backend returned results for different simulation inputs.")
  }
  if (!result.explanation || !["demo", "live"].includes(result.source)) throw new Error("Simulation provenance is unavailable.")
  return result
}
