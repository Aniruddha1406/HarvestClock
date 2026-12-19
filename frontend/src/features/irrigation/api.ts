import { API_BASE_URL } from "../../services/api"

export type CropKey = "wheat" | "mustard" | "peas" | "potato" | "cauliflower" | "spinach"
export type GrowthStage = "initial" | "development" | "mid_season" | "late_season"
export type SoilType = "sandy" | "sandy_loam" | "loam" | "clay_loam" | "clay" | "black_cotton"
export type IrrigationMethod = "drip" | "sprinkler" | "furrow" | "flood"

export type IrrigationReference = {
  methodology: string
  crops: Array<{
    key: CropKey
    name: string
    kc: Record<GrowthStage, number>
    root_depth_m: Record<GrowthStage, number>
    depletion_fraction: number
    frost_threshold_c: number
    cold_wave_threshold_c: number
    frost_sensitive: boolean
    cold_advisory: string
    notes: string
  }>
  growth_stages: Array<{ key: GrowthStage; label: string }>
  soils: Array<{
    key: SoilType
    name: string
    fc_mm_per_m: number
    wp_mm_per_m: number
    available_water_mm_per_m: number
    infiltration_note: string
  }>
  methods: Array<{
    key: IrrigationMethod
    name: string
    efficiency: number
    efficiency_pct: number
    energy_cost_inr_per_1000l: number
    description: string
  }>
}

export type IrrigationWeatherDay = {
  day: string
  min_temp_c: number
  max_temp_c: number
  mean_humidity_pct: number
  rain_mm: number
  wind_speed_max_kmh: number
  solar_radiation_mj_m2: number
  et0_mm: number
  et0_source: "open_meteo_penman_monteith" | "hargreaves_fallback" | "sample_estimate"
}

export type IrrigationWeather = {
  latitude: number
  longitude: number
  timezone: string
  source: "live" | "sample"
  provider: string
  is_fallback: boolean
  notice: string | null
  days: IrrigationWeatherDay[]
}

export type IrrigationPlotSummary = {
  plot_id: string
  crop_key: CropKey
  crop_label: string
  acreage: number
  soil_type: SoilType
  growth_stage: GrowthStage
  irrigation_method: IrrigationMethod
  latest_estimated_moisture_pct: number | null
  moisture_source: "sensor_anchored" | "estimated_water_balance"
  sensor_moisture_pct: number | null
  next_action: string
  needs_attention: boolean
  water_need_7d_litres: number
  water_consumed_litres: number
  savings_7d_litres: number
  savings_pct: number
  cost_saved_7d_inr: number
  estimated_cost_7d_inr: number
  baseline_assumption: string
}

export type IrrigationDayPlan = {
  plot_id: string
  crop_key: CropKey
  crop_label: string
  day: string
  et0_mm: number
  kc: number
  etc_mm: number
  rainfall_mm: number
  effective_rain_mm: number
  min_temp_c: number
  max_temp_c: number
  depletion_start_mm: number
  depletion_end_mm: number
  taw_mm: number
  raw_mm: number
  moisture_before_pct: number
  moisture_after_pct: number
  estimated_moisture_pct: number
  moisture_source: "sensor_anchored" | "estimated_water_balance"
  action: "irrigate_now" | "irrigate_planned" | "skip_rain" | "monitor" | "completed"
  net_irrigation_mm: number
  gross_irrigation_mm: number
  recommended_litres: number
  estimated_cost_inr: number
  staged_followup: boolean
  reason: string
  completed: boolean
  actual_litres: number | null
  cold_advisory: string | null
}

export type ColdWeatherAdvisory = {
  plot_id: string
  crop_label: string
  day: string
  severity: "frost_watch" | "cold_wave" | "rainfall_shift"
  min_temp_c: number
  rain_mm: number
  message: string
}

export type IrrigationAlert = {
  kind: "upcoming" | "rain_change" | "missed" | "frost_watch"
  severity: "info" | "warning" | "high"
  plot_id: string
  crop_label: string
  day: string
  message: string
}

export type IrrigationLogEntry = {
  id: string
  farm_id: string
  plot_id: string
  crop_key: CropKey
  crop_label: string
  day: string
  planned_litres: number
  actual_litres: number
  notes: string
  completed: boolean
}

export type IrrigationDashboardData = {
  farm_id: string
  farm_name: string
  using_suggested_defaults: boolean
  weather: IrrigationWeather
  summary: {
    total_area_acres: number
    plot_count: number
    crops_needing_attention: number
    estimated_water_need_7d_litres: number
    water_consumed_litres: number
    baseline_water_7d_litres: number
    potential_savings_litres: number
    potential_savings_pct: number
    estimated_irrigation_cost_7d_inr: number
    estimated_cost_saved_7d_inr: number
  }
  plots: IrrigationPlotSummary[]
  schedule: IrrigationDayPlan[]
  advisories: ColdWeatherAdvisory[]
  alerts: IrrigationAlert[]
  history: {
    logs: IrrigationLogEntry[]
    crop_totals_litres: Record<string, number>
  }
  assumptions_note: string
}

export type CalculateWaterPayload = {
  crop_key: CropKey
  growth_stage: GrowthStage
  soil_type: SoilType
  irrigation_method: IrrigationMethod
  acreage: number
  et0_mm: number
  rain_mm: number
  sensor_moisture_pct: number | null
  days_since_last_watered?: number | null
  initial_moisture_pct: number
}

export type CalculateWaterResult = {
  crop: string
  crop_key: CropKey
  growth_stage: GrowthStage
  soil_type: string
  irrigation_method: string
  efficiency_pct: number
  acreage: number
  et0_mm_per_day: number
  kc: number
  etc_mm_per_day: number
  rainfall_mm: number
  effective_rainfall_mm: number
  root_depth_m: number
  taw_mm: number
  raw_mm: number
  max_single_dose_mm: number
  current_depletion_mm: number
  projected_depletion_mm: number
  moisture_pct: number
  moisture_after_pct: number
  moisture_source: "actual_sensor" | "estimated"
  irrigation_needed_now: boolean
  staged_followup: boolean
  simple_recommendation: string
  net_irrigation_mm: number
  gross_irrigation_mm: number
  daily_crop_water_litres: number
  recommended_irrigation_litres: number
  energy_cost_inr_per_1000l: number
  estimated_cost_inr: number
  formula: string
  cold_advisory: string
  assumption_note: string
}

async function irrRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = (await res.json()) as { detail?: unknown }
      if (typeof body?.detail === "string") detail = body.detail
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

export const irrigationApi = {
  reference: () => irrRequest<IrrigationReference>("/api/irrigation/reference"),
  dashboard: (farmId: string) =>
    irrRequest<IrrigationDashboardData>(`/api/irrigation/dashboard/${encodeURIComponent(farmId)}`),
  calculate: (payload: CalculateWaterPayload) =>
    irrRequest<CalculateWaterResult>("/api/irrigation/calculate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createPlot: (
    farmId: string,
    payload: {
      crop_key: CropKey
      crop_label?: string
      acreage: number
      soil_type: SoilType
      growth_stage: GrowthStage
      irrigation_method: IrrigationMethod
      sensor_moisture_pct: number | null
      days_since_last_watered?: number | null
      initial_moisture_pct: number
      baseline_method?: IrrigationMethod
      baseline_interval_days?: number
      baseline_depth_mm?: number
    },
  ) =>
    irrRequest<IrrigationPlotSummary>(`/api/irrigation/plots/${encodeURIComponent(farmId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deletePlot: (farmId: string, plotId: string) =>
    irrRequest<{ deleted: boolean }>(
      `/api/irrigation/plots/${encodeURIComponent(farmId)}/${encodeURIComponent(plotId)}`,
      { method: "DELETE" },
    ),
  recordLog: (
    farmId: string,
    payload: {
      plot_id: string
      day: string
      planned_litres: number
      actual_litres: number
      notes?: string
    },
  ) =>
    irrRequest<IrrigationLogEntry>(`/api/irrigation/logs/${encodeURIComponent(farmId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
}
