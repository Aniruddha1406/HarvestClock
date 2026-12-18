import { Eye, GitCompareArrows, Sparkles } from "lucide-react"
import { Card } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { money, type SavedPlanRecord } from "../../services/api"
import { formatDay } from "./calendarModel"
import { DEMO_PLAN_PRESETS, type DemoPlanPreset } from "./demoPlansData"

export function DemoPlansSection({
  activePlanId,
  compareIds,
  onToggleCompare,
  onInspectDemo,
  onUseAsStartingPoint,
  onCompareSelected,
  onClearCompare,
}: {
  activePlanId: string | null
  compareIds: string[]
  onToggleCompare: (record: SavedPlanRecord) => void
  onInspectDemo: (preset: DemoPlanPreset) => void
  onUseAsStartingPoint: (preset: DemoPlanPreset) => void
  onCompareSelected: () => void
  onClearCompare?: () => void
}) {
  return (
    <Card title="Demo harvest plans (sample strategies)">
      <div className="hc-demo-header">
        <p className="muted">
          Explore predefined sample strategies to see how crop mix, budget, and labour affect returns.
          Inspecting a demo plan never saves or approves it in your personal history.
        </p>
        {compareIds.length > 0 && (
          <div className="hc-compare-btn-group">
            {compareIds.length >= 2 && (
              <Button type="button" variant="outline" onClick={onCompareSelected}>
                <GitCompareArrows size={15} /> Compare selected ({compareIds.length}/3)
              </Button>
            )}
            {onClearCompare && (
              <Button type="button" variant="ghost" onClick={onClearCompare}>
                Clear compare ({compareIds.length})
              </Button>
            )}
          </div>
        )}
      </div>

      <div className="hc-demo-grid">
        {DEMO_PLAN_PRESETS.map(preset => {
          const { record } = preset
          const isInspecting = activePlanId === record.plan_id
          const isChecked = compareIds.includes(record.plan_id)
          const peakWorkers = Math.max(
            0,
            ...record.plan.allocations.map(a => a.workers),
          )
          const cropNames = record.crops.map(c => c.name).join(", ")
          const scheduleText =
            record.as_of && record.through
              ? `${formatDay(record.as_of)} – ${formatDay(record.through)}`
              : "—"

          return (
            <article
              key={preset.id}
              className={"hc-demo-card" + (isInspecting ? " is-active-demo" : "")}
            >
              <div className="hc-demo-card-top">
                <div>
                  <span className="badge badge-amber">Sample · Not saved</span>
                  <h3>{preset.name}</h3>
                </div>
                <label className="hc-demo-compare-check">
                  <input
                    type="checkbox"
                    checked={isChecked}
                    disabled={!isChecked && compareIds.length >= 3}
                    onChange={() => onToggleCompare(record)}
                    aria-label={`Select ${preset.name} for comparison`}
                  />
                  <span>Compare</span>
                </label>
              </div>

              <p className="muted hc-demo-tagline">{preset.tagline}</p>

              <dl className="hc-demo-stats">
                <div>
                  <dt>Est. net return</dt>
                  <dd><strong>{money(record.totals.net_paise)}</strong></dd>
                </div>
                <div>
                  <dt>Operating budget</dt>
                  <dd>{money(record.operating_budget_paise)}</dd>
                </div>
                <div>
                  <dt>Schedule</dt>
                  <dd>{scheduleText}</dd>
                </div>
                <div>
                  <dt>Labour</dt>
                  <dd>{record.resources.workers} workers (peak {peakWorkers}/lot)</dd>
                </div>
              </dl>

              <p className="hc-demo-crops">
                <strong>Crops ({record.crop_count}):</strong> {cropNames}
              </p>
              <p className="hc-demo-risk">
                <strong>Weather risk:</strong> {preset.weatherRisks[0]}
              </p>

              <div className="hc-demo-actions">
                <Button
                  type="button"
                  variant={isInspecting ? "default" : "outline"}
                  onClick={() => onInspectDemo(preset)}
                >
                  <Eye size={14} /> {isInspecting ? "Inspecting" : "Inspect details"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => onUseAsStartingPoint(preset)}
                >
                  <Sparkles size={14} /> Use as starting point
                </Button>
              </div>
            </article>
          )
        })}
      </div>
    </Card>
  )
}
