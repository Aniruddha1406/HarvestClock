import { api } from "../../services/api"
import type { FarmDigitalTwinProps } from "./plot-state"

/** Explicit fixture preview. This function never changes the saved farm. */
export async function loadDemoFarmTwin(): Promise<FarmDigitalTwinProps> {
  const [farm, { plan, weather }] = await Promise.all([api.preview(), api.intelligence()])
  return { farm, plan, weather, asOf: weather.as_of }
}
