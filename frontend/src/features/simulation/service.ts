import type { components } from "../../types/api"

export type Simulation = components["schemas"]["Simulation"]
export type SimulationRequest = components["schemas"]["SimulateRequest"]

export async function runSimulation(request: SimulationRequest, signal: AbortSignal): Promise<Simulation> {
  const base = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1").replace(/\/$/, "")
  const response = await fetch(base + "/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal,
  })
  if (!response.ok) {
    if (response.status === 501) throw new Error("The simulation service is awaiting backend integration.")
    if (response.status === 404) throw new Error("This farm or crop is unavailable on the server. Local farm data needs to be synchronized.")
    if (response.status === 409) throw new Error("The backend could not produce this comparison within the supplied constraints.")
    if (response.status === 422) throw new Error("The backend rejected the simulation inputs. Check the crop, market and comparison date.")
    throw new Error("Simulation request failed. Please try again.")
  }
  const result: Simulation = await response.json()
  for (const key of ["harvest_now", "wait", "store"] as const) {
    const item = result[key]
    if (!item || ![item.revenue_paise, item.cost_paise, item.net_paise].every(Number.isSafeInteger)) {
      throw new Error("The backend returned an incomplete comparison.")
    }
  }
  if (Object.entries(request).some(([key, value]) => value !== undefined && result.request?.[key as keyof SimulationRequest] !== value)) {
    throw new Error("The backend returned results for different simulation inputs.")
  }
  if (!result.explanation || !["demo", "live"].includes(result.source)) throw new Error("Simulation provenance is unavailable.")
  return result
}
