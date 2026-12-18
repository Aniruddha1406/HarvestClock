import { useMemo, useState } from "react"
import { AnimatePresence, motion, useReducedMotion } from "framer-motion"
import {
  ArrowRight,
  ArrowRightLeft,
  Ban,
  CheckCircle2,
  CloudRain,
  Lock,
  PlusCircle,
  Snowflake,
  Truck,
  Users,
  Warehouse,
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
import type { Farm, OptimizationResult, WeatherForecast } from "./calendarModel"
import { formatDay, formatMoney } from "./calendarModel"
import {
  buildCrisisComparison,
  type ActivityChangeStatus,
  type DiffedActivity,
} from "./calendarDiff"

const STATUS_META: Record<
  ActivityChangeStatus,
  { label: string; className: string }
> = {
  completed: { label: "Completed (unchanged)", className: "hc-diff-completed" },
  unchanged: { label: "Unchanged", className: "hc-diff-unchanged" },
  moved: { label: "Moved", className: "hc-diff-moved" },
  cancelled: { label: "Cancelled", className: "hc-diff-cancelled" },
  added: { label: "Added", className: "hc-diff-added" },
}

function StatusIcon({ status }: { status: ActivityChangeStatus }) {
  if (status === "completed") return <Lock size={13} aria-hidden="true" />
  if (status === "moved") return <ArrowRightLeft size={13} aria-hidden="true" />
  if (status === "cancelled") return <Ban size={13} aria-hidden="true" />
  if (status === "added") return <PlusCircle size={13} aria-hidden="true" />
  return <CheckCircle2 size={13} aria-hidden="true" />
}

export function CrisisCalendarComparison({
  originalResult,
  revisedResult,
  farm,
  weather,
  asOf,
}: {
  originalResult: OptimizationResult
  revisedResult: OptimizationResult
  farm: Farm
  weather?: WeatherForecast
  asOf: string
}) {
  const reduced = useReducedMotion()
  const [viewMode, setViewMode] = useState<"side-by-side" | "original" | "revised">("side-by-side")
  const [metricChart, setMetricChart] = useState<"storage" | "workers" | "truck" | "net">("storage")

  const comparison = useMemo(
    () => buildCrisisComparison(originalResult, revisedResult, farm, weather, asOf, 7),
    [originalResult, revisedResult, farm, weather, asOf],
  )

  const cropNames = useMemo(
    () => new Map(farm.crops.map(c => [c.id, c.name])),
    [farm.crops],
  )

  const chartConfig = {
    storage: {
      title: "Before vs. after cold storage occupancy (kg)",
      origKey: "originalStorageKg",
      revKey: "revisedStorageKg",
      unit: "kg",
    },
    workers: {
      title: "Before vs. after worker utilization",
      origKey: "originalWorkers",
      revKey: "revisedWorkers",
      unit: "workers",
    },
    truck: {
      title: "Before vs. after transportation dispatch (kg)",
      origKey: "originalTruckKg",
      revKey: "revisedTruckKg",
      unit: "kg",
    },
    net: {
      title: "Before vs. after daily net returns",
      origKey: "originalNetPaise",
      revKey: "revisedNetPaise",
      unit: "INR",
    },
  }[metricChart]

  const changedActivities = comparison.activities.filter(
    a => a.status !== "unchanged",
  )

  return (
    <section className="hc-crisis-comparison" aria-label="Crisis schedule comparison">
      <div className="hc-comparison-toolbar">
        <ul className="hc-diff-legend" aria-label="Schedule change legend">
          {(["moved", "cancelled", "added", "completed", "unchanged"] as const).map(st => (
            <li key={st} className={`hc-diff-pill ${STATUS_META[st].className}`}>
              <StatusIcon status={st} />
              <span>{STATUS_META[st].label}</span>
            </li>
          ))}
        </ul>

        <div className="hc-calendar-controls" role="group" aria-label="Schedule comparison view">
          {(
            [
              ["side-by-side", "Side-by-side"],
              ["original", "Original"],
              ["revised", "Revised"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              aria-pressed={viewMode === id}
              onClick={() => setViewMode(id)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={viewMode}
          initial={reduced ? false : { opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduced ? undefined : { opacity: 0, y: -4 }}
          transition={reduced ? { duration: 0 } : { duration: 0.18 }}
          className="hc-side-by-side-grid"
          data-view={viewMode}
        >
          {(viewMode === "side-by-side" || viewMode === "original") && (
            <div className="hc-compare-column">
              <h3>Original schedule ({originalResult.plan.status})</h3>
              <div className="hc-compare-days">
                {comparison.dayRows.map(row => (
                  <DayCard
                    key={`orig-${row.date}`}
                    date={row.date}
                    workers={row.originalWorkers}
                    maxWorkers={farm.resources.workers}
                    truckKg={row.originalTruckKg}
                    maxTruckKg={farm.resources.truck_kg_per_day}
                    storageKg={row.originalStorageKg}
                    netPaise={row.originalNetPaise}
                    weather={row.originalDay?.weather}
                    allocations={row.originalDay?.allocations ?? []}
                    cropNames={cropNames}
                    asOf={asOf}
                    diffed={comparison.activities}
                    side="original"
                  />
                ))}
              </div>
            </div>
          )}

          {(viewMode === "side-by-side" || viewMode === "revised") && (
            <div className="hc-compare-column">
              <h3>Revised schedule ({revisedResult.plan.status})</h3>
              <div className="hc-compare-days">
                {comparison.dayRows.map(row => (
                  <DayCard
                    key={`rev-${row.date}`}
                    date={row.date}
                    workers={row.revisedWorkers}
                    maxWorkers={farm.resources.workers}
                    truckKg={row.revisedTruckKg}
                    maxTruckKg={farm.resources.truck_kg_per_day}
                    storageKg={row.revisedStorageKg}
                    netPaise={row.revisedNetPaise}
                    weather={row.revisedDay?.weather}
                    allocations={row.revisedDay?.allocations ?? []}
                    cropNames={cropNames}
                    asOf={asOf}
                    diffed={comparison.activities}
                    side="revised"
                  />
                ))}
              </div>
            </div>
          )}
        </motion.div>
      </AnimatePresence>

      <div className="hc-diff-activities-block">
        <h3>Activity transitions (moved, cancelled, added &amp; completed)</h3>
        {changedActivities.length === 0 ? (
          <p className="muted">No activity changes between original and revised schedules.</p>
        ) : (
          <ul className="hc-diff-activity-list">
            {changedActivities.map(item => (
              <li key={item.key} className={`hc-diff-row ${STATUS_META[item.status].className}`}>
                <span className="hc-diff-pill-inline">
                  <StatusIcon status={item.status} />
                  {STATUS_META[item.status].label}
                </span>
                <strong>{cropNames.get(item.cropId) ?? item.cropId}</strong>
                {item.status === "moved" && item.original && item.revised && (
                  <span>
                    Harvest {formatDay(item.original.harvest_day)} / Sale{" "}
                    {formatDay(item.original.sale_day)} ({item.original.quantity_kg} kg){" "}
                    <ArrowRight size={13} aria-hidden="true" /> Harvest{" "}
                    {formatDay(item.revised.harvest_day)} / Sale{" "}
                    {formatDay(item.revised.sale_day)} ({item.revised.quantity_kg} kg)
                  </span>
                )}
                {item.status === "cancelled" && item.original && (
                  <span>
                    Was Harvest {formatDay(item.original.harvest_day)} / Sale{" "}
                    {formatDay(item.original.sale_day)} ({item.original.quantity_kg} kg)
                  </span>
                )}
                {item.status === "added" && item.revised && (
                  <span>
                    New Harvest {formatDay(item.revised.harvest_day)} / Sale{" "}
                    {formatDay(item.revised.sale_day)} ({item.revised.quantity_kg} kg)
                  </span>
                )}
                {item.status === "completed" && item.original && (
                  <span>
                    Completed {formatDay(item.original.sale_day)} ({item.original.quantity_kg} kg) — unchanged
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="hc-before-after-chart-block">
        <div className="hc-chart-header-row">
          <h3>{chartConfig.title}</h3>
          <div className="hc-calendar-controls" role="group" aria-label="Before and after chart metric">
            {(
              [
                ["storage", "Storage"],
                ["workers", "Workers"],
                ["truck", "Transport"],
                ["net", "Net returns"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={metricChart === k}
                onClick={() => setMetricChart(k)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="hc-chart" role="img" aria-label={chartConfig.title}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={comparison.dayRows} margin={{ top: 8, right: 12, bottom: 2, left: 0 }}>
              <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="date"
                tickFormatter={v => formatDay(String(v))}
                tick={{ fontSize: 11, fill: "#69766c" }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                width={48}
                tick={{ fontSize: 10, fill: "#69766c" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={v =>
                  metricChart === "net"
                    ? `₹${Math.round(Number(v) / 1000) / 10}k`
                    : String(v)
                }
              />
              <Tooltip
                labelFormatter={v => formatDay(String(v), { weekday: "short", year: "numeric" })}
                formatter={v =>
                  metricChart === "net"
                    ? formatMoney(Number(v))
                    : `${Number(v).toLocaleString("en-IN")} ${chartConfig.unit}`
                }
              />
              <Legend />
              <Bar
                name="Original"
                dataKey={chartConfig.origKey}
                fill="#8ca092"
                radius={[4, 4, 0, 0]}
                isAnimationActive={false}
              />
              <Bar
                name="Revised"
                dataKey={chartConfig.revKey}
                fill="#29734f"
                radius={[4, 4, 0, 0]}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="hc-loss-breakdown-block">
        <h3>Scheduled quantities and returns by crop</h3>
        <div className="crisis-table-wrap">
          <table className="crisis-table">
            <thead>
              <tr>
                <th>Crop</th>
                <th>Total lot</th>
                <th>Original unscheduled</th>
                <th>Revised unscheduled</th>
                <th>Additional quantity scheduled</th>
                <th>Original plan → revised estimate</th>
              </tr>
            </thead>
            <tbody>
              {comparison.cropLosses.map(row => (
                <tr key={row.cropId}>
                  <td><strong>{row.cropName}</strong></td>
                  <td>{row.totalKg.toLocaleString("en-IN")} kg</td>
                  <td>{row.originalUnscheduledKg.toLocaleString("en-IN")} kg</td>
                  <td>{row.revisedUnscheduledKg.toLocaleString("en-IN")} kg</td>
                  <td>{row.lossAvoidedKg.toLocaleString("en-IN")} kg</td>
                  <td>
                    {row.originalUnscheduledKg === row.totalKg ? "No sales scheduled" : formatMoney(row.originalNetPaise)} <ArrowRight size={12} aria-hidden="true" />{" "}
                    <strong>{row.revisedUnscheduledKg === row.totalKg ? "No sales scheduled" : formatMoney(row.revisedNetPaise)}</strong>{" "}
                    {row.netDeltaPaise !== 0 && <small className={row.netDeltaPaise >= 0 ? "delta-pos" : "delta-neg"}>
                      ({row.netDeltaPaise >= 0 ? "+" : ""}
                      {formatMoney(row.netDeltaPaise)})
                    </small>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

function DayCard({
  date,
  workers,
  maxWorkers,
  truckKg,
  maxTruckKg,
  storageKg,
  netPaise,
  weather,
  allocations,
  cropNames,
  asOf,
  diffed,
  side,
}: {
  date: string
  workers: number
  maxWorkers: number
  truckKg: number
  maxTruckKg: number
  storageKg: number
  netPaise: number
  weather?: WeatherForecast["days"][number]
  allocations: Farm["crops"] extends never ? never : import("./calendarModel").Allocation[]
  cropNames: Map<string, string>
  asOf: string
  diffed: DiffedActivity[]
  side: "original" | "revised"
}) {
  return (
    <article className="hc-day">
      <header className="hc-day-heading">
        <div>
          <span>{formatDay(date, { weekday: "short" })}</span>
          <strong>{formatDay(date)}</strong>
        </div>
        {weather && (
          <span
            className={`hc-weather ${weather.frost_risk_pct > 0 || weather.rain_mm > 0 ? "risk" : ""}`}
            title={`${weather.frost_risk_pct}% frost risk · ${weather.rain_mm} mm rain`}
          >
            <Snowflake size={13} aria-hidden="true" />
            {weather.frost_risk_pct}%
            {weather.rain_mm > 0 && (
              <>
                <CloudRain size={13} aria-hidden="true" />
                {weather.rain_mm} mm
              </>
            )}
          </span>
        )}
      </header>
      <div className="hc-day-stats">
        <span><Users size={13} aria-hidden="true" /> {workers}/{maxWorkers}</span>
        <span><Truck size={13} aria-hidden="true" /> {truckKg}/{maxTruckKg} kg</span>
      </div>
      {allocations.length ? (
        <ul className="hc-compare-allocs">
          {allocations.map((alloc, i) => {
            const match = diffed.find(d =>
              side === "original" ? d.original === alloc : d.revised === alloc,
            )
            const st: ActivityChangeStatus =
              alloc.sale_day < asOf ? "completed" : (match?.status ?? "unchanged")
            return (
              <li key={i} className={`hc-compare-alloc ${STATUS_META[st].className}`}>
                <StatusIcon status={st} />
                <span>
                  <strong>{cropNames.get(alloc.crop_id) ?? alloc.crop_id}</strong> ·{" "}
                  {alloc.harvest_day === date ? "Harvest" : "Sell"}{" "}
                  {alloc.quantity_kg.toLocaleString("en-IN")} kg
                </span>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="hc-no-activity">No scheduled activity</p>
      )}
      <div className="hc-day-footer">
        <span><Warehouse size={13} aria-hidden="true" /> {storageKg} kg</span>
        <strong>{formatMoney(netPaise)}</strong>
      </div>
    </article>
  )
}
