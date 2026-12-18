import { useMemo } from "react"
import { X } from "lucide-react"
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
import { Card } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { money, type SavedPlanRecord } from "../../services/api"
import { buildCalendarDays, formatDay, formatMoney } from "./calendarModel"

export function MultiPlanComparison({
  plans,
  onClose,
}: {
  plans: SavedPlanRecord[]
  onClose: () => void
}) {
  const summaries = useMemo(() => {
    return plans.map(record => {
      const syntheticFarm = {
        id: record.farm_id,
        name: record.name,
        district: "",
        state: "",
        latitude: 0,
        longitude: 0,
        timezone: "Asia/Kolkata" as const,
        currency: "INR" as const,
        resources: record.resources,
        crops: record.crops,
        source: record.source,
      }
      const result = {
        plan: record.plan,
        explanation: record.explanation,
        warnings: record.warnings,
      }
      const start =
        record.as_of ||
        record.plan.allocations.map(a => a.harvest_day).sort()[0] ||
        new Date().toISOString().slice(0, 10)
      const endIso = [
        record.through,
        ...record.plan.allocations.map(a => a.sale_day),
      ]
        .filter((d): d is string => Boolean(d))
        .sort()
        .at(-1)
      const spanDays = endIso
        ? Math.max(14, Math.round((Date.parse(`${endIso}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86400000) + 1)
        : 14
      const days = buildCalendarDays(result, syntheticFarm, undefined, start, spanDays)

      const totalScheduledKg = record.plan.allocations.reduce((s, a) => s + a.quantity_kg, 0)
      const totalWorkerDays = days.reduce((s, d) => s + d.workers, 0)
      const peakWorkers = days.reduce((m, d) => Math.max(m, d.workers), 0)
      const peakTruckKg = days.reduce((m, d) => Math.max(m, d.truckKg), 0)
      const peakStorageKg = days.reduce((m, d) => Math.max(m, d.storageKg), 0)
      const harvestDays = [...new Set(record.plan.allocations.map(a => a.harvest_day))].sort()
      const scheduleRange =
        harvestDays.length > 0
          ? `${formatDay(harvestDays[0])} – ${formatDay(harvestDays[harvestDays.length - 1])}`
          : "No allocations"

      return {
        record,
        shortLabel: `${record.name.slice(0, 18)} (${record.plan_id.slice(0, 6)})`,
        netInr: Math.round(record.totals.net_paise / 100),
        budgetInr: Math.round(record.operating_budget_paise / 100),
        netPaise: record.totals.net_paise,
        revenuePaise: record.totals.revenue_paise,
        costPaise: record.totals.cost_paise,
        budgetPaise: record.operating_budget_paise,
        cropNames: record.crops.map(c => c.name).join(", ") || "None",
        totalScheduledKg,
        scheduleRange,
        allocationCount: record.plan.allocations.length,
        totalWorkerDays,
        peakWorkers,
        peakTruckKg,
        peakStorageKg,
      }
    })
  }, [plans])

  if (plans.length < 2) return null

  const allSame = (values: (string | number)[]) => new Set(values).size <= 1
  const identicalMetrics: string[] = []
  if (allSame(summaries.map(s => s.netPaise))) {
    identicalMetrics.push(`Estimated net return (${formatMoney(summaries[0].netPaise)})`)
  }
  if (allSame(summaries.map(s => s.budgetPaise))) {
    identicalMetrics.push(`Operating budget (${money(summaries[0].budgetPaise)})`)
  }
  if (allSame(summaries.map(s => s.cropNames))) {
    identicalMetrics.push(`Crop combination (${summaries[0].cropNames})`)
  }
  if (allSame(summaries.map(s => s.peakWorkers))) {
    identicalMetrics.push(`Peak workers (${summaries[0].peakWorkers}/day)`)
  }

  const highestNet = summaries.reduce((best, s) => (s.netPaise > best.netPaise ? s : best), summaries[0])
  const lowestBudget = summaries.reduce((best, s) => (s.budgetPaise < best.budgetPaise ? s : best), summaries[0])
  const lowestLabour = summaries.reduce((best, s) => (s.totalWorkerDays < best.totalWorkerDays ? s : best), summaries[0])

  return (
    <div id="hc-comparison-panel">
    <Card title={`Comparing ${plans.length} harvest plans`}>
      <div className="hc-comparison-header">
        <p className="muted">
          Objective comparison of persisted optimizer results, resource utilization, and risk warnings.
        </p>
        <Button type="button" variant="outline" onClick={onClose}>
          <X size={15} /> Close comparison
        </Button>
      </div>

      <div className="hc-comparison-insights">
        {!allSame(summaries.map(s => s.netPaise)) && (
          <div className="hc-insight-pill">
            <strong>Highest net return:</strong> {highestNet.record.name} ({formatMoney(highestNet.netPaise)})
          </div>
        )}
        {!allSame(summaries.map(s => s.budgetPaise)) && (
          <div className="hc-insight-pill">
            <strong>Lowest operating budget:</strong> {lowestBudget.record.name} ({money(lowestBudget.budgetPaise)})
          </div>
        )}
        {!allSame(summaries.map(s => s.totalWorkerDays)) && (
          <div className="hc-insight-pill">
            <strong>Lowest labour demand:</strong> {lowestLabour.record.name} ({lowestLabour.totalWorkerDays} worker-days)
          </div>
        )}
      </div>

      {identicalMetrics.length > 0 && (
        <p className="hc-identical-note muted">
          <strong>Identical across selected plans:</strong> {identicalMetrics.join(" · ")}.
        </p>
      )}

      <div className="hc-calendar-charts">
        <section className="hc-chart-card">
          <div className="hc-chart-heading">
            <h3>Estimated net returns vs. operating budget (INR)</h3>
          </div>
          <div className="hc-chart" role="img" aria-label="Net returns vs operating budget chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summaries} margin={{ top: 8, right: 12, bottom: 2, left: 0 }}>
                <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="shortLabel" tick={{ fontSize: 11, fill: "#69766c" }} axisLine={false} tickLine={false} />
                <YAxis width={54} tick={{ fontSize: 10, fill: "#69766c" }} axisLine={false} tickLine={false} />
                <Tooltip formatter={v => `₹${Number(v).toLocaleString("en-IN")}`} />
                <Legend />
                <Bar name="Net return (INR)" dataKey="netInr" fill="#29734f" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Bar name="Operating budget (INR)" dataKey="budgetInr" fill="#8ca092" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="hc-chart-card">
          <div className="hc-chart-heading">
            <h3>Peak daily resource utilization</h3>
          </div>
          <div className="hc-chart" role="img" aria-label="Peak resource utilization chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summaries} margin={{ top: 8, right: 12, bottom: 2, left: 0 }}>
                <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="shortLabel" tick={{ fontSize: 11, fill: "#69766c" }} axisLine={false} tickLine={false} />
                <YAxis yAxisId="kg" width={54} tick={{ fontSize: 10, fill: "#69766c" }} axisLine={false} tickLine={false} />
                <YAxis yAxisId="workers" orientation="right" width={36} allowDecimals={false} tick={{ fontSize: 10, fill: "#397358" }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Legend />
                <Bar yAxisId="workers" name="Peak workers" dataKey="peakWorkers" fill="#397358" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Bar yAxisId="kg" name="Peak truck (kg)" dataKey="peakTruckKg" fill="#d19435" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Bar yAxisId="kg" name="Peak storage (kg)" dataKey="peakStorageKg" fill="#5b90a1" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <div className="hc-saved-table-wrap">
        <table className="hc-saved-table">
          <thead>
            <tr>
              <th>Metric</th>
              {summaries.map(s => (
                <th key={s.record.plan_id}>
                  {s.record.name}
                  <div><code className="hc-plan-id-code">{s.record.plan_id.slice(0, 12)}</code></div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>Status</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  <span className={"badge " + (s.record.status === "approved" ? "badge-green" : "badge-amber")}>
                    {s.record.status}
                  </span>
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Estimated net returns</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id} className={!allSame(summaries.map(x => x.netPaise)) ? "is-diff-cell" : ""}>
                  <strong>{formatMoney(s.netPaise)}</strong>
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Gross revenue / cost</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  {money(s.revenuePaise)} / {money(s.costPaise)}
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Operating budget</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>{money(s.budgetPaise)}</td>
              ))}
            </tr>
            <tr>
              <td><strong>Crop combination</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  {s.record.crop_count} crops ({s.totalScheduledKg.toLocaleString("en-IN")} kg scheduled)
                  <div className="muted">{s.cropNames}</div>
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Harvest schedule</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  {s.scheduleRange} ({s.allocationCount} allocations)
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Labour requirements</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  Peak {s.peakWorkers}/{s.record.resources.workers} workers · {s.totalWorkerDays} worker-days
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Resource utilization</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  Truck peak {s.peakTruckKg.toLocaleString("en-IN")}/{s.record.resources.truck_kg_per_day.toLocaleString("en-IN")} kg · Storage peak {s.peakStorageKg.toLocaleString("en-IN")}/{s.record.resources.storage.capacity_kg.toLocaleString("en-IN")} kg
                </td>
              ))}
            </tr>
            <tr>
              <td><strong>Weather risks &amp; warnings</strong></td>
              {summaries.map(s => (
                <td key={s.record.plan_id}>
                  {s.record.warnings.length ? s.record.warnings.join(" · ") : "No warnings recorded"}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
    </div>
  )
}
