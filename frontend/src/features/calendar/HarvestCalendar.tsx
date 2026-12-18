import { useMemo, useState, type FormEvent } from "react"
import { AlertTriangle, CloudRain, RefreshCw, Snowflake, Truck, Users, Warehouse, X } from "lucide-react"
import type { components } from "../../types/api"
import { CalendarCharts } from "./CalendarCharts"
import { buildCalendarDays, formatDay, formatMoney, formatRatePerKg, getPlanWarnings, type CalendarDay, type Farm, type Markets, type OptimizationResult, type WeatherForecast } from "./calendarModel"
import "./calendar.css"

export type HarvestCalendarProps = {
  result: OptimizationResult
  farm: Farm
  markets: Markets
  weather?: WeatherForecast
  startDate?: string
  initialDays?: 7 | 14
  onActivitySelect?: (allocation: components["schemas"]["Allocation"]) => void
  onCarryover?: (day: string, actualHarvestKg: Record<string, number>) => Promise<void>
}

function parseActualKg(raw: string | undefined, maxKg: number): number {
  if (raw === undefined || raw.trim() === "") return 0
  const n = Number(raw)
  if (!Number.isFinite(n)) return 0
  return Math.max(0, Math.min(maxKg, Math.round(n)))
}

function buildAllocationReasons(
  allocation: components["schemas"]["Allocation"],
  crop: Farm["crops"][number] | undefined,
  marketName: string,
  farm: Farm,
  markets: Markets,
  weather: WeatherForecast | undefined,
  result: OptimizationResult,
  lotWorkers: number,
  perWorkerKg: number,
  nightsHeld: number,
): string[] {
  const reasons: string[] = []
  const unitRate = allocation.quantity_kg > 0 ? Math.round(allocation.revenue_paise / allocation.quantity_kg) : 0
  const totalNet = result.plan.totals.net_paise || result.plan.allocations.reduce((s, a) => s + a.net_paise, 0)
  const sharePct = totalNet > 0 ? Math.round((allocation.net_paise / totalNet) * 1000) / 10 : 0

  if (crop) {
    const dayWeather = weather?.days.find(d => d.day === allocation.harvest_day)
    const weatherPart = dayWeather
      ? ` with ${dayWeather.frost_risk_pct}% frost risk${dayWeather.rain_mm > 0 ? ` and ${dayWeather.rain_mm} mm rain` : ""}`
      : ""
    reasons.push(
      `Date fit: ${formatDay(allocation.harvest_day)} lies within ${crop.name}’s harvest window (${formatDay(crop.window_start)}–${formatDay(crop.window_end)})${weatherPart}.`,
    )
  }

  const allQuotesForCrop = markets.markets.flatMap(m =>
    m.quotes
      .filter(q => q.crop_id === allocation.crop_id)
      .map(q => ({ marketId: m.id, marketName: m.name, ...q })),
  )
  const matchedQuote = allQuotesForCrop.find(
    q => q.marketId === allocation.market_id && q.day === allocation.sale_day,
  )
  const bestQuote = allQuotesForCrop.reduce<(typeof allQuotesForCrop)[number] | null>(
    (best, q) => (!best || q.price_paise_per_kg > best.price_paise_per_kg ? q : best),
    null,
  )

  if (bestQuote && unitRate > 0) {
    if (unitRate >= bestQuote.price_paise_per_kg) {
      reasons.push(
        `Price maximization: Captures the peak observed rate (${formatRatePerKg(unitRate)}) at ${marketName} on ${formatDay(allocation.sale_day)}${matchedQuote ? ` (market demand cap ${matchedQuote.demand_kg.toLocaleString("en-IN")} kg/day)` : ""}.`,
      )
    } else {
      reasons.push(
        `Market routing: Sold at ${marketName} at ${formatRatePerKg(unitRate)} (peak ${formatRatePerKg(bestQuote.price_paise_per_kg)} on ${formatDay(bestQuote.day)} at ${bestQuote.marketName} was constrained by transport/storage/demand caps).`,
      )
    }
  } else if (unitRate > 0) {
    reasons.push(
      `Market rate: Realizes ${formatRatePerKg(unitRate)} at ${marketName} on ${formatDay(allocation.sale_day)}.`,
    )
  }

  if (nightsHeld > 0) {
    reasons.push(
      `Storage timing: Held ${nightsHeld} night(s) after picking so dispatch lands on ${formatDay(allocation.sale_day)} when net margin (${formatMoney(allocation.net_paise)}) peaks after storage charges.`,
    )
  } else {
    reasons.push(
      `Same-day dispatch: Picked and trucked on ${formatDay(allocation.sale_day)} to avoid overnight storage costs and post-harvest spoilage.`,
    )
  }

  const sameCropAllocs = result.plan.allocations.filter(a => a.crop_id === allocation.crop_id)
  const totalScheduledForCrop = sameCropAllocs.reduce((s, a) => s + a.quantity_kg, 0)
  const truckPct = farm.resources.truck_kg_per_day > 0
    ? Math.round((allocation.quantity_kg / farm.resources.truck_kg_per_day) * 100)
    : 0
  const splitNote =
    sameCropAllocs.length > 1
      ? ` (split from ${totalScheduledForCrop.toLocaleString("en-IN")} kg total to balance daily limits)`
      : crop && totalScheduledForCrop < crop.quantity_kg
        ? ` (${(crop.quantity_kg - totalScheduledForCrop).toLocaleString("en-IN")} kg could not fit within tight labour/truck limits)`
        : " (completes the full scheduled crop batch)"
  reasons.push(
    `Amount sizing (${allocation.quantity_kg.toLocaleString("en-IN")} kg): Assigns ${lotWorkers} of ${farm.resources.workers} worker(s) (~${perWorkerKg.toLocaleString("en-IN")} kg/worker) and ${truckPct}% of daily truck capacity${splitNote}; contributes ${formatMoney(allocation.net_paise)} (${sharePct}% of total est. returns).`,
  )

  const cropLower = (crop?.name ?? allocation.crop_id).toLowerCase()
  for (const r of result.explanation.reasons) {
    if (r.toLowerCase().includes(cropLower) || r.toLowerCase().includes("rescheduled")) {
      reasons.push(r)
    }
  }
  return reasons
}

export function HarvestCalendar({ result, farm, markets, weather, startDate, initialDays = 7, onActivitySelect, onCarryover }: HarvestCalendarProps) {
  const start = startDate ?? weather?.as_of ?? result.plan.allocations.map(item => item.harvest_day).sort()[0] ?? new Date().toISOString().slice(0, 10)
  const lastAllocDay = result.plan.allocations.map(item => item.sale_day).sort().at(-1)
  const allocSpanDays = lastAllocDay
    ? Math.max(1, Math.round((Date.parse(`${lastAllocDay}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86400000) + 1)
    : initialDays
  const fullSpan = Math.min(45, Math.max(14, allocSpanDays))
  const smartInitialRange: 7 | 14 | "all" =
    allocSpanDays > 14 ? "all" : allocSpanDays > 7 ? 14 : initialDays

  const [range, setRange] = useState<7 | 14 | "all">(smartInitialRange)
  const [selected, setSelected] = useState<components["schemas"]["Allocation"] | null>(null)
  const [carryoverDay, setCarryoverDay] = useState<CalendarDay | null>(null)
  const [actualInputs, setActualInputs] = useState<Record<string, string>>({})
  const [carryoverBusy, setCarryoverBusy] = useState(false)
  const [carryoverError, setCarryoverError] = useState<string | null>(null)
  const dayCount = range === "all" ? fullSpan : range
  const days = useMemo(() => buildCalendarDays(result, farm, weather, start, dayCount, markets), [result, farm, weather, start, dayCount, markets])
  const warnings = useMemo(() => getPlanWarnings(result, farm), [result, farm])
  const crops = useMemo(() => new Map(farm.crops.map(crop => [crop.id, crop])), [farm.crops])
  const marketsById = useMemo(() => new Map(markets.markets.map(market => [market.id, market])), [markets.markets])

  const cropSummary = useMemo(() => {
    const totalPlanNet =
      result.plan.totals.net_paise ||
      result.plan.allocations.reduce((sum, a) => sum + a.net_paise, 0)
    const map = new Map<string, { cropId: string; cropName: string; totalKg: number; revenuePaise: number; netPaise: number }>()
    for (const a of result.plan.allocations) {
      const prev = map.get(a.crop_id) ?? {
        cropId: a.crop_id,
        cropName: crops.get(a.crop_id)?.name ?? a.crop_id,
        totalKg: 0,
        revenuePaise: 0,
        netPaise: 0,
      }
      prev.totalKg += a.quantity_kg
      prev.revenuePaise += a.revenue_paise
      prev.netPaise += a.net_paise
      map.set(a.crop_id, prev)
    }
    return [...map.values()]
      .sort((a, b) => b.netPaise - a.netPaise)
      .map(item => ({
        ...item,
        avgRatePaisePerKg: item.totalKg > 0 ? Math.round(item.revenuePaise / item.totalKg) : 0,
        sharePct: totalPlanNet > 0 ? Math.round((item.netPaise / totalPlanNet) * 1000) / 10 : 0,
      }))
  }, [result.plan.allocations, result.plan.totals.net_paise, crops])

  function selectActivity(allocation: components["schemas"]["Allocation"]) {
    setSelected(allocation)
    onActivitySelect?.(allocation)
  }

  function openCarryover(day: CalendarDay) {
    const defaults: Record<string, string> = {}
    for (const item of day.workerBreakdown) {
      defaults[item.cropId] = String(item.totalKg)
    }
    setActualInputs(defaults)
    setCarryoverError(null)
    setCarryoverDay(day)
  }

  async function submitCarryover(event: FormEvent) {
    event.preventDefault()
    if (!carryoverDay || !onCarryover) return
    const parsedPayload: Record<string, number> = {}
    for (const item of carryoverDay.workerBreakdown) {
      parsedPayload[item.cropId] = parseActualKg(actualInputs[item.cropId], item.totalKg)
    }
    setCarryoverBusy(true)
    setCarryoverError(null)
    try {
      await onCarryover(carryoverDay.date, parsedPayload)
      setCarryoverDay(null)
    } catch (err) {
      setCarryoverError(err instanceof Error ? err.message : "Could not reschedule remaining harvest.")
    } finally {
      setCarryoverBusy(false)
    }
  }

  return <section className="hc-calendar" aria-label="Harvest calendar">
    <header className="hc-calendar-header">
      <div><p className="eyebrow">PLAN {result.plan.id} · {result.plan.source.toUpperCase()} DATA</p><h2>Harvest calendar</h2><p>Daily harvest, dispatch and resource use from the optimizer result.</p></div>
      <div className="hc-calendar-controls" role="group" aria-label="Calendar range">
        {([7, 14, "all"] as const).map(value => (
          <button
            key={String(value)}
            type="button"
            aria-pressed={range === value}
            onClick={() => setRange(value)}
          >
            {value === "all" ? `Full plan (${fullSpan}d)` : `${value} days`}
          </button>
        ))}
      </div>
    </header>

    <div className="hc-calendar-summary" aria-label="Plan totals">
      <div><span>Expected net return</span><strong>{formatMoney(result.plan.totals.net_paise)}</strong></div>
      <div><span>Scheduled harvest</span><strong>{result.plan.allocations.reduce((sum, item) => sum + item.quantity_kg, 0).toLocaleString("en-IN")} kg</strong></div>
      <div><span>Plan status</span><strong className="hc-status">{result.plan.status}</strong></div>
    </div>

    {cropSummary.length > 0 && (
      <section className="hc-crop-contrib" aria-label="Crop contribution to total estimated returns">
        <h3>Crop return contributions</h3>
        <div className="hc-crop-contrib-grid">
          {cropSummary.map(item => (
            <div className="hc-crop-contrib-pill" key={item.cropId}>
              <div>
                <strong>{item.cropName}</strong>
                <span>{item.totalKg.toLocaleString("en-IN")} kg · avg {formatRatePerKg(item.avgRatePaisePerKg)}</span>
              </div>
              <div className="hc-crop-contrib-val">
                <strong>{formatMoney(item.netPaise)}</strong>
                <span>{item.sharePct}% of total</span>
              </div>
            </div>
          ))}
        </div>
      </section>
    )}

    <div className="hc-day-grid" data-range={dayCount}>
      {days.map(day => <article className={`hc-day ${day.conflicts.length ? "has-conflict" : ""}`} key={day.date}>
        <header className="hc-day-heading"><div><span>{formatDay(day.date, { weekday: "short" })}</span><strong>{formatDay(day.date)}</strong></div>{day.weather && <span className={`hc-weather ${day.weather.frost_risk_pct > 0 || day.weather.rain_mm > 0 ? "risk" : ""}`} title={`${day.weather.frost_risk_pct}% frost risk · ${day.weather.rain_mm} mm rain`}><Snowflake size={14}/>{day.weather.frost_risk_pct}%{day.weather.rain_mm > 0 && <><CloudRain size={14}/>{day.weather.rain_mm} mm</>}</span>}</header>
        <div className="hc-day-stats"><span><Users size={14}/>{day.workers}/{farm.resources.workers}</span><span><Truck size={14}/>{day.soldKg}/{farm.resources.truck_kg_per_day} kg</span></div>
        {day.workerBreakdown.length > 0 && (
          <ul className="hc-worker-breakdown" aria-label="Worker allocation">
            {day.workerBreakdown.map(item => (
              <li key={item.cropId}>
                <span>{item.cropName}</span>
                <strong>{item.workers}w · {item.kgPerWorker.toLocaleString("en-IN")} kg/w</strong>
              </li>
            ))}
            {day.idleWorkers > 0 && (
              <li className="is-idle">
                <span>Unassigned</span>
                <span>{day.idleWorkers} worker(s)</span>
              </li>
            )}
          </ul>
        )}
        {day.allocations.length ? <div className="hc-activities">{day.allocations.map((allocation, index) => {
          const crop = crops.get(allocation.crop_id)
          const market = marketsById.get(allocation.market_id)
          const allocRate = allocation.quantity_kg > 0 ? Math.round(allocation.revenue_paise / allocation.quantity_kg) : 0
          return <button className="hc-activity" type="button" key={`${allocation.crop_id}-${allocation.market_id}-${allocation.harvest_day}-${allocation.sale_day}-${index}`} onClick={() => selectActivity(allocation)} aria-label={`${crop?.name ?? allocation.crop_id}, ${allocation.quantity_kg} kilograms, ${allocation.harvest_day === day.date ? "harvest" : "sale"}`}>
            <span className="hc-activity-title">{crop?.name ?? allocation.crop_id}</span>
            <span>
              {allocation.harvest_day === day.date && <>Harvest {allocation.quantity_kg.toLocaleString("en-IN")} kg</>}
              {allocation.harvest_day !== day.date && <>Sell {allocation.quantity_kg.toLocaleString("en-IN")} kg</>}
              {allocRate > 0 ? ` · ${formatRatePerKg(allocRate)}` : ""}
            </span>
            <small>
              {allocation.harvest_day < allocation.sale_day
                ? allocation.harvest_day === day.date
                  ? `Store until ${formatDay(allocation.sale_day)} · est. ${formatMoney(allocation.net_paise)}`
                  : `Harvested ${formatDay(allocation.harvest_day)} · +${formatMoney(allocation.net_paise)} net`
                : `Sell same day · +${formatMoney(allocation.net_paise)} net`} · {market?.name ?? allocation.market_id}
            </small>
          </button>
        })}</div> : <p className="hc-no-activity">No scheduled activity</p>}
        {day.cropReturns.length > 0 && (
          <ul className="hc-crop-returns" aria-label="Daily crop rate and return contribution">
            {day.cropReturns.map(cr => (
              <li key={cr.cropId}>
                <span>{cr.cropName}{cr.ratePaisePerKg ? ` @ ${formatRatePerKg(cr.ratePaisePerKg)}` : ""}</span>
                {cr.soldKg > 0 ? (
                  <strong>+{formatMoney(cr.netPaise)} ({cr.shareOfTotalPct}%)</strong>
                ) : (
                  <span className="is-stored">Held → {cr.laterSaleDay ? formatDay(cr.laterSaleDay) : "later"}</span>
                )}
              </li>
            ))}
          </ul>
        )}
        <div className="hc-day-footer"><span><Warehouse size={14}/>{day.storageKg} kg held</span><strong>{formatMoney(day.netPaise)}{day.totalReturnSharePct > 0 ? <small className="hc-day-share"> ({day.totalReturnSharePct}%)</small> : null}</strong></div>
        {onCarryover && day.harvestedKg > 0 && (
          <button type="button" className="hc-carryover-btn" onClick={() => openCarryover(day)}>
            <RefreshCw size={12} />
            Log EOD harvest / reschedule
          </button>
        )}
        {day.conflicts.length > 0 && <ul className="hc-conflicts" aria-label="Schedule conflicts">{day.conflicts.map(item => <li key={item}>{item}</li>)}</ul>}
      </article>)}
    </div>

    <CalendarCharts days={days} workerCapacity={farm.resources.workers} truckCapacityKg={farm.resources.truck_kg_per_day} storageCapacityKg={farm.resources.storage.capacity_kg}/>

    {selected && (() => {
      const selectedCrop = crops.get(selected.crop_id)
      const marketName = marketsById.get(selected.market_id)?.name ?? selected.market_id
      const rate = selectedCrop?.kg_per_worker_day ?? 0
      const lotWorkers = rate > 0 ? Math.max(1, Math.ceil(selected.quantity_kg / rate)) : selected.workers
      const perWorkerKg = Math.round(selected.quantity_kg / Math.max(1, lotWorkers))
      const nightsHeld = Math.round((Date.parse(selected.sale_day) - Date.parse(selected.harvest_day)) / 86400000)
      const unitRate = selected.quantity_kg > 0 ? Math.round(selected.revenue_paise / selected.quantity_kg) : 0
      const reasons = buildAllocationReasons(
        selected,
        selectedCrop,
        marketName,
        farm,
        markets,
        weather,
        result,
        lotWorkers,
        perWorkerKg,
        nightsHeld,
      )
      return (
        <div className="hc-dialog-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setSelected(null) }}>
          <section className="hc-activity-dialog" role="dialog" aria-modal="true" aria-labelledby="hc-activity-title">
            <button type="button" className="hc-dialog-close" aria-label="Close activity details" onClick={() => setSelected(null)}><X size={19}/></button>
            <h2 id="hc-activity-title">{selectedCrop?.name ?? selected.crop_id}</h2>
            <p className="hc-dialog-subtitle">Harvest {formatDay(selected.harvest_day, { year: "numeric" })} · Sale {formatDay(selected.sale_day, { year: "numeric" })}</p>
            <dl className="hc-detail-grid">
              <div><dt>Destination</dt><dd>{marketName}</dd></div>
              <div><dt>Quantity &amp; rate</dt><dd>{selected.quantity_kg.toLocaleString("en-IN")} kg{unitRate > 0 ? ` · ${formatRatePerKg(unitRate)}` : ""}</dd></div>
              <div><dt>Workers &amp; load</dt><dd>{lotWorkers} worker(s) · ~{perWorkerKg.toLocaleString("en-IN")} kg/w</dd></div>
              <div><dt>Storage</dt><dd>{nightsHeld > 0 ? `${nightsHeld} night(s) held` : "Same-day dispatch"}</dd></div>
              <div><dt>Estimated net return</dt><dd>{formatMoney(selected.net_paise)} <small className="hc-net-sub">(gross {formatMoney(selected.revenue_paise)} − cost {formatMoney(selected.cost_paise)})</small></dd></div>
            </dl>
            <div className="hc-explanation">
              <h3>Why this date &amp; amount</h3>
              <ul>
                {reasons.map(reason => <li key={reason}>{reason}</li>)}
              </ul>
            </div>
            {warnings.length > 0 && <p className="hc-dialog-warning"><AlertTriangle size={15}/>Plan contains warnings; review them before acting.</p>}
          </section>
        </div>
      )
    })()}

    {carryoverDay && (
      <div className="hc-dialog-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget && !carryoverBusy) setCarryoverDay(null) }}>
        <section className="hc-activity-dialog" role="dialog" aria-modal="true" aria-labelledby="hc-carryover-title">
          <button type="button" className="hc-dialog-close" aria-label="Close carryover form" disabled={carryoverBusy} onClick={() => setCarryoverDay(null)}><X size={19}/></button>
          <h2 id="hc-carryover-title">End-of-day harvest · {formatDay(carryoverDay.date, { year: "numeric" })}</h2>
          <p className="hc-dialog-subtitle">Enter actual kg completed today. Any unfinished quantity is automatically rescheduled onto later days within each crop’s window.</p>
          <form onSubmit={submitCarryover} className="hc-carryover-form">
            <div className="hc-carryover-list">
              {carryoverDay.workerBreakdown.map(item => {
                const rawVal = actualInputs[item.cropId] ?? String(item.totalKg)
                const parsedActual = parseActualKg(rawVal, item.totalKg)
                const shortfall = Math.max(0, item.totalKg - parsedActual)
                return (
                  <label className="hc-carryover-row" key={item.cropId}>
                    <div>
                      <strong>{item.cropName}</strong>
                      <small>Planned {item.totalKg.toLocaleString("en-IN")} kg ({item.workers} workers · {item.kgPerWorker.toLocaleString("en-IN")} kg/w)</small>
                      {shortfall > 0 && <span className="hc-carryover-rem">Will reschedule {shortfall.toLocaleString("en-IN")} kg</span>}
                    </div>
                    <input
                      type="number"
                      min={0}
                      max={item.totalKg}
                      step={1}
                      value={rawVal}
                      onChange={event => {
                        setActualInputs(prev => ({ ...prev, [item.cropId]: event.target.value }))
                      }}
                    />
                  </label>
                )
              })}
            </div>
            {carryoverError && <p className="hc-dialog-warning" role="alert"><AlertTriangle size={15}/>{carryoverError}</p>}
            <div className="hc-carryover-actions">
              <button type="button" className="hc-btn-secondary" disabled={carryoverBusy} onClick={() => setCarryoverDay(null)}>Cancel</button>
              <button type="submit" className="hc-btn-primary" disabled={carryoverBusy}>
                {carryoverBusy ? "Rescheduling…" : "Reschedule remaining harvest"}
              </button>
            </div>
          </form>
        </section>
      </div>
    )}
  </section>
}
