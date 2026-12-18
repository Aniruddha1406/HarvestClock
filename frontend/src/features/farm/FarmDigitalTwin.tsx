import { useId, useState } from "react"
import { motion, useReducedMotion } from "framer-motion"
import { AlertTriangle, ArrowRightLeft, Snowflake } from "lucide-react"
import { buildPlots, plotDate, statuses, type FarmDigitalTwinProps, type ScheduleChangeKind } from "./plot-state"
import "./farm-digital-twin.css"

const changeLabels: Record<ScheduleChangeKind, string> = {
  moved: "Schedule moved",
  reduced: "Volume reduced",
  added: "Schedule added",
  cancelled: "Schedule cancelled",
  unchanged: "Unchanged",
}

const number = new Intl.NumberFormat("en-IN")

function PlotTerrain({ variant }: { variant: number }) {
  const pattern = useId()
  return (
    <svg className="farm-plot-terrain" viewBox="0 0 300 160" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <pattern id={pattern} width="12" height="12" patternUnits="userSpaceOnUse" patternTransform={`rotate(${[24, -23, 8, 38, -12, 17][variant % 6]})`}>
          <path d="M 2 0 V 12 M 6 0 V 12" fill="none" stroke="currentColor" strokeWidth="1"/>
        </pattern>
      </defs>
      <path d="M 2 2 H 298 V 158 H 2 Z" fill="var(--plot-fill)" stroke="currentColor" strokeWidth="3"/>
      <path d="M 0 111 Q 80 153 158 98 T 300 89 V 160 H 0 Z" fill={`url(#${pattern})`}/>
      <path d="M 0 111 Q 80 153 158 98 T 300 89" fill="none" stroke="currentColor" strokeWidth="2"/>
    </svg>
  )
}

export function FarmDigitalTwin(props: FarmDigitalTwinProps) {
  const { farm, loading } = props
  const heading = useId()
  const details = useId()
  const reduced = useReducedMotion()
  const [selection, setSelection] = useState<{ farmId: string; cropId: string } | null>(null)
  const plots = loading ? [] : buildPlots(props)
  const selected = plots.find(plot => selection?.farmId === farm?.id && selection?.cropId === plot.crop.id)

  return (
    <div className="farm-digital-twin" aria-labelledby={heading} aria-busy={loading || undefined}>
      <header>
        <h2 id={heading}>Farm digital twin</h2>
        <p>Schematic plot layout. Plot shapes and positions are illustrative.</p>
      </header>
      {loading ? <p role="status">Loading farm plots…</p> : !plots.length ? (
        <p role="status">{farm ? "Add a crop lot to see it on the map." : "Choose a farm to see its plots."}</p>
      ) : (
        <>
          <ul className="farm-map-legend" aria-label="Plot status legend">
            {Object.entries(statuses).map(([status, label]) => (
              <li key={status} data-status={status}><span className="farm-map-swatch" aria-hidden="true"/>{label}</li>
            ))}
            <li><span className="farm-map-swatch farm-map-simulated" aria-hidden="true"/><Snowflake size={12} aria-hidden="true"/>Simulated weather risk</li>
            <li><span className="farm-map-swatch farm-map-crisis" aria-hidden="true"/><AlertTriangle size={12} aria-hidden="true"/>Crisis affected</li>
          </ul>
          <ul className="farm-map-plots" aria-label={farm?.name + " crop plots"}>
            {plots.map((plot, index) => {
              const { crop } = plot
              const active = selected?.crop.id === crop.id
              return (
                <li key={crop.id}>
                  <motion.button
                    type="button"
                    className={"farm-map-plot" + (plot.crisisAffected ? " is-crisis-affected" : "")}
                    data-status={plot.status}
                    data-crisis={plot.crisisAffected ? "true" : undefined}
                    aria-label={`Plot ${index + 1} · ${crop.name} · ${statuses[plot.status]}${plot.crisisAffected ? " · crisis affected" : ""}${plot.scheduleChange ? ` · ${changeLabels[plot.scheduleChange]}` : ""}${plot.simulatedWeather ? " · simulated weather risk" : ""}`}
                    aria-expanded={active}
                    aria-controls={details}
                    onClick={() => setSelection(active || !farm ? null : { farmId: farm.id, cropId: crop.id })}
                    whileHover={reduced ? undefined : { y: -2 }}
                    whileTap={reduced ? undefined : { scale: 0.98 }}
                    transition={reduced ? { duration: 0 } : { duration: 0.16 }}
                  >
                    <PlotTerrain variant={index}/>
                    <span className="farm-map-plot-name">{crop.name}</span>
                    <span className="farm-map-plot-status">{statuses[plot.status]}</span>
                    {plot.crisisAffected && (
                      <span className="farm-map-crisis-label">
                        <AlertTriangle size={12} aria-hidden="true"/> Crisis affected
                      </span>
                    )}
                    {plot.scheduleChange && plot.scheduleChange !== "unchanged" && (
                      <span className="farm-map-change-label" data-change={plot.scheduleChange}>
                        <ArrowRightLeft size={12} aria-hidden="true"/> {changeLabels[plot.scheduleChange]}
                      </span>
                    )}
                    {plot.simulatedWeather && <span className="farm-map-simulation-label"><Snowflake size={12} aria-hidden="true"/> Simulated weather risk</span>}
                    {plot.demo && <span className="farm-map-demo">Demo data included</span>}
                    <span>Expected yield · {number.format(crop.quantity_kg)} kg</span>
                    <span>Maturity · {plot.maturity === null ? "Unmeasured" : `${number.format(plot.maturity)}%`}</span>
                    <span>Harvest window · {plotDate(crop.window_start)} – {plotDate(crop.window_end)}</span>
                    <span>{plot.vulnerability}</span>
                    <span>Action · {plot.action}</span>
                  </motion.button>
                </li>
              )
            })}
          </ul>
          <div id={details} className="farm-map-details" aria-live="polite" aria-atomic="true">
            {selected ? (
              <motion.div key={selected.crop.id} initial={reduced ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.18 }}>
                <h3>{selected.crop.name} plot details</h3>
                <dl>
                  <dt>Expected yield</dt><dd>{number.format(selected.crop.quantity_kg)} kg</dd>
                  <dt>Maturity</dt><dd>{selected.maturity === null ? "No measurement available" : `${number.format(selected.maturity)}%`}</dd>
                  <dt>Harvest window</dt><dd>{plotDate(selected.crop.window_start)} – {plotDate(selected.crop.window_end)}</dd>
                  <dt>Weather vulnerability</dt><dd>{selected.vulnerability}{selected.weatherContext && <><br/>{selected.weatherContext}</>}</dd>
                  <dt>Current action</dt><dd>{selected.action}</dd>
                </dl>
                {selected.demo && <p>Includes demonstration data.</p>}
                {!!selected.events.length && <div><h4>Simulated disruptions</h4><ul>{selected.events.map((event, index) => <li key={index}>{event}</li>)}</ul></div>}
              </motion.div>
            ) : <p>Select a plot for details.</p>}
          </div>
        </>
      )}
    </div>
  )
}
