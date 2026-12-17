import {
  Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts"
import type { CalendarDay } from "./calendarModel"
import { formatDay, formatMoney } from "./calendarModel"

export type CalendarChartsProps = {
  days: CalendarDay[]
  workerCapacity: number
  truckCapacityKg: number
  storageCapacityKg: number
}

export function CalendarCharts({ days, workerCapacity, truckCapacityKg, storageCapacityKg }: CalendarChartsProps) {
  const datasets = [
    { key: "workers", title: "Worker utilization", unit: "workers", capacity: workerCapacity, color: "#29734f" },
    { key: "truckKg", title: "Transportation utilization", unit: "kg dispatched", capacity: truckCapacityKg, color: "#d19435" },
    { key: "storageKg", title: "Cold storage occupancy", unit: "kg held overnight", capacity: storageCapacityKg, color: "#5b90a1" },
    { key: "netPaise", title: "Expected daily net returns", unit: "net INR", capacity: undefined, color: "#54734e" },
  ] as const

  return <div className="hc-calendar-charts">
    {datasets.map(chart => <section className="hc-chart-card" key={chart.key}>
      <div className="hc-chart-heading"><h3>{chart.title}</h3>{chart.capacity !== undefined && <span>Capacity {chart.capacity.toLocaleString("en-IN")} {chart.unit === "workers" ? "workers" : "kg"}</span>}</div>
      <div className="hc-chart" role="img" aria-label={`${chart.title} chart`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={days} margin={{ top: 8, right: 10, bottom: 2, left: 0 }}>
            <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false}/>
            <XAxis dataKey="date" tickFormatter={value => formatDay(String(value))} tick={{ fontSize: 11, fill: "#69766c" }} axisLine={false} tickLine={false}/>
            <YAxis width={42} tick={{ fontSize: 10, fill: "#69766c" }} axisLine={false} tickLine={false} tickFormatter={value => chart.key === "netPaise" ? `₹${Math.round(Number(value) / 1000) / 10}k` : String(value)}/>
            <Tooltip labelFormatter={value => formatDay(String(value), { weekday: "short", year: "numeric" })} formatter={value => chart.key === "netPaise" ? [formatMoney(Number(value)), "Net return"] : [`${Number(value).toLocaleString("en-IN")} ${chart.unit}`, chart.title]}/>
            {chart.capacity !== undefined && <ReferenceLine y={chart.capacity} stroke="#b06c49" strokeDasharray="4 4"/>}
            {chart.capacity !== undefined && <Bar dataKey={chart.key} fill={chart.color} radius={[4, 4, 0, 0]} maxBarSize={34} isAnimationActive={false}/>} 
            {chart.capacity === undefined && <Bar dataKey="netPaise" fill={chart.color} radius={[4, 4, 0, 0]} maxBarSize={34} isAnimationActive={false}/>} 
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>)}
  </div>
}
