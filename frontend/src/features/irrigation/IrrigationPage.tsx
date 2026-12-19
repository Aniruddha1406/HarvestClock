import { useEffect, useState, type FormEvent } from "react"
import {
  AlertTriangle,
  Calculator,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CloudRain,
  Droplets,
  Gauge,
  History,
  Loader2,
  RefreshCw,
  Snowflake,
  Trash2,
  TrendingDown,
  Wind,
} from "lucide-react"
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { Reveal } from "../../components/visuals"
import { dateLabel } from "../../services/api"
import {
  irrigationApi,
  type CalculateWaterResult,
  type CropKey,
  type GrowthStage,
  type IrrigationDashboardData,
  type IrrigationDayPlan,
  type IrrigationMethod,
  type IrrigationReference,
  type SoilType,
} from "./api"
import "./irrigation.css"

type TabId = "overview" | "calculator" | "calendar" | "advisories"

const ACTION_LABELS: Record<IrrigationDayPlan["action"], string> = {
  irrigate_now: "Water today",
  irrigate_planned: "Plan watering",
  skip_rain: "Wait for rainfall",
  monitor: "No watering needed",
  completed: "Watered",
}

function fmtLitres(val: number): string {
  return `${Math.round(val).toLocaleString("en-IN")} L`
}

function fmtInr(val: number): string {
  return `₹${val.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
}

export function IrrigationPage({ farmId }: { farmId: string }) {
  const [tab, setTab] = useState<TabId>("overview")
  const [reference, setReference] = useState<IrrigationReference | null>(null)
  const [dashboard, setDashboard] = useState<IrrigationDashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [refreshTick, setRefreshTick] = useState(0)

  // Farmer-friendly inputs
  const [cropKey, setCropKey] = useState<CropKey>("wheat")
  const [growthStage, setGrowthStage] = useState<GrowthStage>("mid_season")
  const [soilType, setSoilType] = useState<SoilType>("loam")
  const [method, setMethod] = useState<IrrigationMethod>("drip")
  const [acreage, setAcreage] = useState("1.5")
  const [daysSinceWatered, setDaysSinceWatered] = useState("4")

  // Optional advanced settings
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [showMath, setShowMath] = useState(false)
  const [sensorMoisture, setSensorMoisture] = useState("")
  const [initialMoisture, setInitialMoisture] = useState("65")
  const [baselineMethod, setBaselineMethod] = useState<IrrigationMethod>("flood")
  const [baselineInterval, setBaselineInterval] = useState("4")

  const [calcResult, setCalcResult] = useState<CalculateWaterResult | null>(null)
  const [calcBusy, setCalcBusy] = useState(false)
  const [saveBusy, setSaveBusy] = useState(false)
  const [calcError, setCalcError] = useState("")

  // Inline completion logger state
  const [loggingKey, setLoggingKey] = useState<string | null>(null)
  const [actualLitresInput, setActualLitresInput] = useState("")
  const [logBusy, setLogBusy] = useState(false)

  useEffect(() => {
    let active = true
    Promise.all([irrigationApi.reference(), irrigationApi.dashboard(farmId)])
      .then(([refData, dashData]) => {
        if (!active) return
        setReference(refData)
        setDashboard(dashData)
        setError("")
      })
      .catch(err => {
        if (!active) return
        setError(err instanceof Error ? err.message : "Could not load Smart Winter Irrigation.")
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [farmId, refreshTick])

  function reload() {
    setLoading(true)
    setRefreshTick(n => n + 1)
  }

  async function handleCalculate(e: FormEvent) {
    e.preventDefault()
    setCalcBusy(true)
    setCalcError("")
    try {
      const todayWeather = dashboard?.weather.days[0]
      const res = await irrigationApi.calculate({
        crop_key: cropKey,
        growth_stage: growthStage,
        soil_type: soilType,
        irrigation_method: method,
        acreage: Math.max(0.05, Number(acreage) || 1),
        et0_mm: todayWeather?.et0_mm ?? 2.0,
        rain_mm: todayWeather?.rain_mm ?? 0.0,
        sensor_moisture_pct: sensorMoisture.trim() === "" ? null : Number(sensorMoisture),
        days_since_last_watered: sensorMoisture.trim() !== "" ? null : (daysSinceWatered.trim() === "" ? null : Math.max(0, Number(daysSinceWatered))),
        initial_moisture_pct: Number(initialMoisture) || 65,
      })
      setCalcResult(res)
    } catch (err) {
      setCalcError(err instanceof Error ? err.message : "Could not calculate watering needs.")
    } finally {
      setCalcBusy(false)
    }
  }

  async function handleSavePlot() {
    setSaveBusy(true)
    setCalcError("")
    try {
      const label = reference?.crops.find(c => c.key === cropKey)?.name ?? cropKey
      await irrigationApi.createPlot(farmId, {
        crop_key: cropKey,
        crop_label: label,
        acreage: Math.max(0.05, Number(acreage) || 1),
        soil_type: soilType,
        growth_stage: growthStage,
        irrigation_method: method,
        sensor_moisture_pct: sensorMoisture.trim() === "" ? null : Number(sensorMoisture),
        days_since_last_watered: sensorMoisture.trim() !== "" ? null : (daysSinceWatered.trim() === "" ? null : Math.max(0, Number(daysSinceWatered))),
        initial_moisture_pct: Number(initialMoisture) || 65,
        baseline_method: baselineMethod,
        baseline_interval_days: Math.max(1, Number(baselineInterval) || 4),
      })
      reload()
      setTab("overview")
    } catch (err) {
      setCalcError(err instanceof Error ? err.message : "Could not save this field.")
    } finally {
      setSaveBusy(false)
    }
  }

  async function handleDeletePlot(plotId: string) {
    try {
      await irrigationApi.deletePlot(farmId, plotId)
      reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove this field.")
    }
  }

  async function handleMarkCompleted(row: IrrigationDayPlan) {
    const litres = Number(actualLitresInput)
    if (Number.isNaN(litres) || litres < 0) return
    setLogBusy(true)
    try {
      await irrigationApi.recordLog(farmId, {
        plot_id: row.plot_id,
        day: row.day,
        planned_litres: row.recommended_litres,
        actual_litres: litres,
      })
      setLoggingKey(null)
      setActualLitresInput("")
      reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save your watering log.")
    } finally {
      setLogBusy(false)
    }
  }

  if (loading && !dashboard) {
    return (
      <div className="loading" role="status">
        <span className="spinner" /> Loading your winter watering plan…
      </div>
    )
  }

  if (error && !dashboard) {
    return (
      <Card title="Smart Winter Irrigation unavailable">
        <p className="error" role="alert">{error}</p>
        <Button type="button" onClick={reload}>Retry</Button>
      </Card>
    )
  }

  if (!dashboard) return null

  const { summary, weather, plots, schedule, advisories, alerts, history } = dashboard
  const cropHistoryRows = Object.entries(history.crop_totals_litres).map(([crop, litres]) => ({
    crop,
    litres: Math.round(litres),
  }))

  const savingsChartData = plots.map(p => ({
    crop: p.crop_label,
    baseline: Math.round(p.water_need_7d_litres + p.savings_7d_litres),
    optimized: Math.round(p.water_need_7d_litres),
  }))

  return (
    <div className="page-stack irr-page">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="status-dot" /> WINTER WATER GUIDE
          </p>
          <h1>Smart Winter Irrigation</h1>
          <p className="muted">
            Simple, weather-aware guidance on when to water, how much water to use, and how to save money for {dashboard.farm_name}.
          </p>
        </div>
        <div className="irr-header-badges">
          <span className={"badge " + (weather.source === "live" ? "badge-green" : "badge-amber")}>
            {weather.source === "live" ? "Live weather forecast" : "Sample winter weather (offline)"}
          </span>
          {dashboard.using_suggested_defaults && (
            <span className="badge irr-badge-blue">Starter fields from your crops</span>
          )}
          <Button type="button" variant="outline" onClick={reload} disabled={loading}>
            <RefreshCw size={14} /> Refresh
          </Button>
        </div>
      </Reveal>

      {weather.notice && (
        <div className="notice" role="status">
          <AlertTriangle size={15} /> {weather.notice}
        </div>
      )}

      {error && (
        <p role="alert" className="error">{error}</p>
      )}

      <div className="irr-tabs" role="tablist" aria-label="Smart Winter Irrigation sections">
        {(
          [
            ["overview", "Overview", Droplets],
            ["calculator", "Water Calculator", Calculator],
            ["calendar", "7-Day Calendar", CalendarDays],
            ["advisories", `Alerts & History (${alerts.length})`, History],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={"irr-tab" + (tab === id ? " is-active" : "")}
            onClick={() => setTab(id)}
          >
            <Icon size={15} /> {label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <>
          <div className="irr-kpi-grid">
            <div className="irr-kpi-card">
              <span className="irr-kpi-label"><Droplets size={14} /> Land area</span>
              <strong className="irr-kpi-value">{summary.total_area_acres} ac</strong>
              <span className="irr-kpi-sub">{summary.plot_count} winter crop field(s)</span>
            </div>
            <div className="irr-kpi-card is-winter">
              <span className="irr-kpi-label"><Gauge size={14} /> Next 7 days water</span>
              <strong className="irr-kpi-value">{fmtLitres(summary.estimated_water_need_7d_litres)}</strong>
              <span className="irr-kpi-sub">Already used: {fmtLitres(summary.water_consumed_litres)}</span>
            </div>
            <div className="irr-kpi-card is-savings">
              <span className="irr-kpi-label"><TrendingDown size={14} /> Water you can save</span>
              <strong className="irr-kpi-value">
                {summary.potential_savings_litres >= 0 ? `${summary.potential_savings_pct}%` : "0%"}
              </strong>
              <span className="irr-kpi-sub">
                {summary.potential_savings_litres >= 0
                  ? `${fmtLitres(summary.potential_savings_litres)} vs. fixed watering`
                  : "Soil is very dry — extra water needed"}
              </span>
            </div>
            <div className="irr-kpi-card is-savings">
              <span className="irr-kpi-label">Money saved (7 days)</span>
              <strong className="irr-kpi-value">
                {summary.estimated_cost_saved_7d_inr >= 0 ? fmtInr(summary.estimated_cost_saved_7d_inr) : "₹0"}
              </strong>
              <span className="irr-kpi-sub">Est. pumping cost: {fmtInr(summary.estimated_irrigation_cost_7d_inr)}</span>
            </div>
            <div className="irr-kpi-card">
              <span className="irr-kpi-label"><AlertTriangle size={14} /> Fields to check</span>
              <strong className="irr-kpi-value">{summary.crops_needing_attention}</strong>
              <span className="irr-kpi-sub">Need water soon or frost watch</span>
            </div>
          </div>

          <Card title="7-Day Weather Forecast">
            <div className="irr-weather-strip">
              {weather.days.map(d => (
                <div
                  key={d.day}
                  className={
                    "irr-weather-day" +
                    (d.min_temp_c <= 2 ? " has-frost" : d.rain_mm >= 2 ? " has-rain" : "")
                  }
                >
                  <strong>{dateLabel(d.day)}</strong>
                  <span><Snowflake size={12} /> {d.min_temp_c}° / {d.max_temp_c}°C</span>
                  <span><CloudRain size={12} /> Rain: {d.rain_mm} mm</span>
                  <span>Humidity: {d.mean_humidity_pct}%</span>
                  <span><Wind size={11} /> Wind: {d.wind_speed_max_kmh} km/h</span>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Your Fields & Soil Moisture">
            {plots.length === 0 ? (
              <Empty title="No fields added yet">
                <p>Open the Water Calculator tab to add your wheat, mustard, peas, potato, cauliflower, or spinach field.</p>
                <Button type="button" onClick={() => setTab("calculator")}>Add first field</Button>
              </Empty>
            ) : (
              <div className="irr-plot-list">
                {plots.map(plot => {
                  const pct = plot.latest_estimated_moisture_pct ?? 0
                  const isLow = pct < 50
                  return (
                    <article key={plot.plot_id} className={"irr-plot-card" + (plot.needs_attention ? " needs-attention" : "")}>
                      <div className="irr-plot-top">
                        <div>
                          <h3>{plot.crop_label}</h3>
                          <span className="muted">
                            {plot.acreage} ac · {plot.soil_type.replace("_", " ")} · {plot.irrigation_method}
                          </span>
                        </div>
                        {!plot.plot_id.startsWith("suggested-") && (
                          <Button
                            type="button"
                            variant="ghost"
                            aria-label={`Remove ${plot.crop_label} field`}
                            onClick={() => void handleDeletePlot(plot.plot_id)}
                          >
                            <Trash2 size={14} />
                          </Button>
                        )}
                      </div>
                      <span className={"badge " + (plot.moisture_source === "sensor_anchored" ? "badge-green" : "irr-badge-blue")}>
                        {plot.moisture_source === "sensor_anchored"
                          ? `Sensor reading: ${plot.sensor_moisture_pct}%`
                          : `Estimated moisture: ${pct}%`}
                      </span>
                      <div className="irr-moisture-bar" aria-label={`Soil moisture ${pct}%`}>
                        <div className={"irr-moisture-fill " + (isLow ? "is-low" : "is-ok")} style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
                      </div>
                      <div className="muted">
                        7-day water: <strong>{fmtLitres(plot.water_need_7d_litres)}</strong>
                        {plot.savings_7d_litres > 0 && (
                          <> · Save <strong>{plot.savings_pct}%</strong> ({fmtInr(plot.cost_saved_7d_inr)})</>
                        )}
                      </div>
                      <span className={"irr-action-pill is-" + plot.next_action}>
                        {ACTION_LABELS[plot.next_action as IrrigationDayPlan["action"]] ?? plot.next_action}
                      </span>
                    </article>
                  )
                })}
              </div>
            )}
          </Card>

          {plots.length > 0 && (
            <div className="irr-chart-grid">
              <Card title="Usual Watering vs. Smart Plan (Litres)">
                <div className="irr-chart-box" role="img" aria-label="Usual watering vs smart plan litres chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={savingsChartData} margin={{ top: 8, right: 12, bottom: 2, left: 4 }}>
                      <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="crop" tick={{ fontSize: 11, fill: "#637366" }} axisLine={false} tickLine={false} />
                      <YAxis width={60} tick={{ fontSize: 10, fill: "#637366" }} axisLine={false} tickLine={false} />
                      <Tooltip formatter={v => fmtLitres(Number(v))} />
                      <Legend />
                      <Bar name="Usual fixed watering" dataKey="baseline" fill="#9fb2b8" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                      <Bar name="Smart winter plan" dataKey="optimized" fill="#397358" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card title="Actual Water Used by Crop (Litres)">
                {cropHistoryRows.length === 0 ? (
                  <Empty title="No watering logged yet">
                    <p>When you water a field, mark it completed in the 7-Day Calendar to track your real water usage.</p>
                  </Empty>
                ) : (
                  <div className="irr-chart-box" role="img" aria-label="Actual water used by crop">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={cropHistoryRows} margin={{ top: 8, right: 12, bottom: 2, left: 4 }}>
                        <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="crop" tick={{ fontSize: 11, fill: "#637366" }} axisLine={false} tickLine={false} />
                        <YAxis width={60} tick={{ fontSize: 10, fill: "#637366" }} axisLine={false} tickLine={false} />
                        <Tooltip formatter={v => fmtLitres(Number(v))} />
                        <Bar name="Water applied (L)" dataKey="litres" fill="#3d7f9f" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Card>
            </div>
          )}

          <p className="muted" style={{ fontSize: 12 }}>{dashboard.assumptions_note}</p>
        </>
      )}

      {tab === "calculator" && reference && (
        <div className="irr-calc-layout">
          <Card title="How much water does your crop need?">
            <form className="irr-calc-form form-stack" onSubmit={e => void handleCalculate(e)}>
              <div className="irr-form-grid">
                <Field label="Which crop?">
                  <select value={cropKey} onChange={e => setCropKey(e.target.value as CropKey)}>
                    {reference.crops.map(c => (
                      <option key={c.key} value={c.key}>{c.name}</option>
                    ))}
                  </select>
                </Field>
                <Field label="Field size (acres)">
                  <input type="number" min="0.05" max="10000" step="0.05" value={acreage} onChange={e => setAcreage(e.target.value)} required />
                </Field>
                <Field label="Crop growth stage">
                  <select value={growthStage} onChange={e => setGrowthStage(e.target.value as GrowthStage)}>
                    {reference.growth_stages.map(s => (
                      <option key={s.key} value={s.key}>{s.label}</option>
                    ))}
                  </select>
                </Field>
                <Field label="Soil type">
                  <select value={soilType} onChange={e => setSoilType(e.target.value as SoilType)}>
                    {reference.soils.map(s => (
                      <option key={s.key} value={s.key}>{s.name}</option>
                    ))}
                  </select>
                </Field>
                <Field label="How do you water?">
                  <select value={method} onChange={e => setMethod(e.target.value as IrrigationMethod)}>
                    {reference.methods.map(m => (
                      <option key={m.key} value={m.key}>{m.name} ({m.efficiency_pct}% efficient)</option>
                    ))}
                  </select>
                </Field>
                <Field label="When did you last water? (days ago)">
                  <input
                    type="number"
                    min="0"
                    max="60"
                    step="1"
                    placeholder="e.g. 4"
                    value={daysSinceWatered}
                    onChange={e => setDaysSinceWatered(e.target.value)}
                  />
                </Field>
              </div>

              <button
                type="button"
                className="irr-tab"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setShowAdvanced(prev => !prev)}
                aria-expanded={showAdvanced}
              >
                {showAdvanced ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                Advanced settings (optional)
              </button>

              {showAdvanced && (
                <div className="irr-form-grid">
                  <Field label="Actual soil sensor reading (%)">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      placeholder="Leave blank to estimate"
                      value={sensorMoisture}
                      onChange={e => setSensorMoisture(e.target.value)}
                    />
                  </Field>
                  <Field label="Custom starting moisture (%)">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      value={initialMoisture}
                      onChange={e => setInitialMoisture(e.target.value)}
                    />
                  </Field>
                  <Field label="Usual watering method (for savings)">
                    <select value={baselineMethod} onChange={e => setBaselineMethod(e.target.value as IrrigationMethod)}>
                      {reference.methods.map(m => (
                        <option key={m.key} value={m.key}>{m.name}</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Usual gap between waterings (days)">
                    <input
                      type="number"
                      min="1"
                      max="30"
                      step="1"
                      value={baselineInterval}
                      onChange={e => setBaselineInterval(e.target.value)}
                    />
                  </Field>
                </div>
              )}

              {calcError && <p role="alert" className="error">{calcError}</p>}
              <div className="actions">
                <Button type="submit" disabled={calcBusy}>
                  {calcBusy ? <><Loader2 size={15} className="spin" /> Checking…</> : "Check Water Need"}
                </Button>
                <Button type="button" variant="outline" onClick={() => void handleSavePlot()} disabled={saveBusy}>
                  {saveBusy ? "Saving…" : "Save This Field"}
                </Button>
              </div>
            </form>
          </Card>

          <Card title="Your Watering Recommendation">
            {!calcResult ? (
              <Empty title="Fill in your field details">
                <p>We&apos;ll check today&apos;s weather and tell you in plain language whether to water today and how much.</p>
              </Empty>
            ) : (
              <div className="irr-calc-result-box">
                <div className="irr-calc-highlight">
                  <span className="muted">
                    {calcResult.irrigation_needed_now ? "Recommended watering today" : "Today's status"}
                  </span>
                  <strong>
                    {calcResult.irrigation_needed_now
                      ? fmtLitres(calcResult.recommended_irrigation_litres)
                      : "No watering needed"}
                  </strong>
                  <span>{calcResult.simple_recommendation}</span>
                  {calcResult.irrigation_needed_now && (
                    <div className="muted" style={{ marginTop: 4 }}>
                      Estimated pumping cost: <strong>{fmtInr(calcResult.estimated_cost_inr)}</strong>
                    </div>
                  )}
                </div>

                <dl className="irr-form-grid" style={{ margin: 0 }}>
                  <div>
                    <dt className="muted">Starting soil moisture</dt>
                    <dd>
                      <strong>{calcResult.moisture_pct}%</strong>{" "}
                      <span className="muted">
                        ({calcResult.moisture_source === "actual_sensor" ? "sensor reading" : "estimated"})
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt className="muted">Moisture after today</dt>
                    <dd><strong>{calcResult.moisture_after_pct}%</strong></dd>
                  </div>
                  <div>
                    <dt className="muted">Expected rainfall</dt>
                    <dd><strong>{calcResult.rainfall_mm} mm</strong></dd>
                  </div>
                  <div>
                    <dt className="muted">Watering method</dt>
                    <dd><strong>{calcResult.irrigation_method} ({calcResult.efficiency_pct}%)</strong></dd>
                  </div>
                </dl>

                <p className="muted" style={{ fontSize: 13 }}>{calcResult.cold_advisory}</p>

                <button
                  type="button"
                  className="irr-tab"
                  style={{ alignSelf: "flex-start" }}
                  onClick={() => setShowMath(prev => !prev)}
                  aria-expanded={showMath}
                >
                  {showMath ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                  How is this calculated?
                </button>

                {showMath && (
                  <div className="irr-advisory-item">
                    <code className="irr-formula-code">{calcResult.formula}</code>
                    <span className="muted">
                      Weather drying rate (ET₀): {calcResult.et0_mm_per_day} mm/d · Crop factor (Kc): {calcResult.kc} ·
                      Daily crop water use (ETc): {calcResult.etc_mm_per_day} mm/d ·
                      Soil holding capacity (TAW / RAW): {calcResult.taw_mm} / {calcResult.raw_mm} mm ·
                      Max safe single dose: {calcResult.max_single_dose_mm} mm net.
                    </span>
                    <span className="muted">{calcResult.assumption_note}</span>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === "calendar" && (
        <Card title="7-Day Smart Watering Calendar">
          {schedule.length === 0 ? (
            <Empty title="No watering schedule yet">
              <p>Add a field in the Water Calculator tab to get a 7-day plan.</p>
            </Empty>
          ) : (
            <div className="irr-table-wrap">
              <table className="irr-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Crop</th>
                    <th>Soil moisture (before → after)</th>
                    <th>Rain expected</th>
                    <th>Water amount</th>
                    <th>Recommendation</th>
                    <th>Why &amp; Log</th>
                  </tr>
                </thead>
                <tbody>
                  {schedule.map(row => {
                    const rowKey = `${row.plot_id}-${row.day}`
                    const isLogging = loggingKey === rowKey
                    return (
                      <tr key={rowKey}>
                        <td><strong>{dateLabel(row.day)}</strong><div className="muted">{row.min_temp_c}°C</div></td>
                        <td><strong>{row.crop_label}</strong></td>
                        <td>
                          <strong>{row.moisture_before_pct}%</strong> → {row.moisture_after_pct}%
                          <div className="muted">
                            {row.moisture_source === "sensor_anchored" ? "Starts from sensor" : "Estimated"}
                          </div>
                        </td>
                        <td>{row.rainfall_mm > 0 ? `${row.rainfall_mm} mm` : "None"}</td>
                        <td>
                          <strong>{row.completed && row.actual_litres !== null ? fmtLitres(row.actual_litres) : fmtLitres(row.recommended_litres)}</strong>
                          {row.estimated_cost_inr > 0 && <div className="muted">{fmtInr(row.estimated_cost_inr)}</div>}
                        </td>
                        <td>
                          <span className={"irr-action-pill is-" + row.action}>
                            {row.completed && <CheckCircle2 size={12} />}
                            {ACTION_LABELS[row.action]}
                          </span>
                        </td>
                        <td>
                          <div>{row.reason}</div>
                          {row.cold_advisory && (
                            <div className="muted" style={{ marginTop: 4 }}>
                              <Snowflake size={12} /> {row.cold_advisory}
                            </div>
                          )}
                          {!row.completed && (row.action === "irrigate_now" || row.action === "irrigate_planned") && (
                            isLogging ? (
                              <div className="irr-log-inline">
                                <input
                                  type="number"
                                  min="0"
                                  step="50"
                                  value={actualLitresInput}
                                  onChange={e => setActualLitresInput(e.target.value)}
                                  placeholder="Litres used"
                                  aria-label="Actual water used in litres"
                                />
                                <Button type="button" disabled={logBusy} onClick={() => void handleMarkCompleted(row)}>
                                  {logBusy ? "Saving…" : "Save"}
                                </Button>
                                <Button type="button" variant="ghost" onClick={() => setLoggingKey(null)}>
                                  Cancel
                                </Button>
                              </div>
                            ) : (
                              <Button
                                type="button"
                                variant="outline"
                                style={{ marginTop: 6 }}
                                onClick={() => {
                                  setLoggingKey(rowKey)
                                  setActualLitresInput(String(Math.round(row.recommended_litres)))
                                }}
                              >
                                Mark as watered
                              </Button>
                            )
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {tab === "advisories" && (
        <div className="irr-calc-layout">
          <Card title="Rain & Cold-Weather Advice">
            {advisories.length === 0 ? (
              <p className="muted">No frost, cold-wave, or rain-related schedule changes in the next 7 days.</p>
            ) : (
              <ul className="irr-advisory-list">
                {advisories.map((adv, idx) => (
                  <li key={`${adv.plot_id}-${adv.day}-${idx}`} className={"irr-advisory-item is-" + adv.severity}>
                    <strong>
                      {adv.severity === "frost_watch" ? "Frost Watch" : adv.severity === "cold_wave" ? "Cool Night Tip" : "Rain Update"} · {dateLabel(adv.day)}
                    </strong>
                    <span>{adv.message}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card title="Alerts & Past Watering">
            {alerts.length > 0 && (
              <ul className="irr-advisory-list" style={{ marginBottom: 16 }}>
                {alerts.map((al, idx) => (
                  <li key={`${al.plot_id}-${al.day}-${idx}`} className="irr-advisory-item">
                    <strong>{al.kind === "frost_watch" ? "Frost Watch" : al.kind === "rain_change" ? "Rain Update" : al.kind === "missed" ? "Missed Watering" : "Reminder"} · {dateLabel(al.day)}</strong>
                    <span>{al.message}</span>
                  </li>
                ))}
              </ul>
            )}
            {history.logs.length === 0 ? (
              <Empty title="No watering logged yet">
                <p>Mark a field as watered in the 7-Day Calendar to build your crop-wise water history.</p>
              </Empty>
            ) : (
              <div className="irr-table-wrap">
                <table className="irr-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Crop</th>
                      <th>Planned</th>
                      <th>Actually used</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.logs.map(entry => (
                      <tr key={entry.id}>
                        <td>{dateLabel(entry.day)}</td>
                        <td>{entry.crop_label}</td>
                        <td>{fmtLitres(entry.planned_litres)}</td>
                        <td><strong>{fmtLitres(entry.actual_litres)}</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
