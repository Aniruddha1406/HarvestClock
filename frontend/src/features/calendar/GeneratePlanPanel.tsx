import { useState, type FormEvent } from "react"
import { AlertCircle, Loader2, Sparkles } from "lucide-react"
import { Card, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { liveApi, type Farm, type GeneratePlanResponse, type SavedPlanRecord } from "../../services/api"
import { addDays } from "./calendarModel"
import type { DemoPlanPreset } from "./demoPlansData"

const STRATEGY_OPTIONS = [
  { value: "best_winter", label: "Best Winter Plan" },
  { value: "low_budget", label: "Low Budget Winter Plan" },
  { value: "max_profit", label: "Maximum Profit Plan" },
  { value: "early_harvest", label: "Early Harvest Strategy" },
  { value: "low_resource", label: "Low Resource Plan" },
  { value: "weather_safe", label: "Weather-Safe Plan" },
  { value: "balanced", label: "Balanced Harvest Plan" },
  { value: "custom", label: "Custom Strategy" },
] as const

export type PlanDraftConfig = {
  name: string
  strategy: string
  asOf: string
  through: string
  cropIds: string[]
  workers: number
  truckKgPerDay: number
  storageCapacityKg: number
  operatingBudgetInr: number
}

export function buildDraftFromFarm(farm: Farm, today: string, preset?: DemoPlanPreset): PlanDraftConfig {
  const maxCropEnd = farm.crops.reduce((m, c) => (c.window_end > m ? c.window_end : m), addDays(today, 7))
  if (!preset) {
    return {
      name: "",
      strategy: "best_winter",
      asOf: today,
      through: maxCropEnd >= today ? maxCropEnd : addDays(today, 7),
      cropIds: farm.crops.map(c => c.id),
      workers: farm.resources.workers,
      truckKgPerDay: farm.resources.truck_kg_per_day,
      storageCapacityKg: farm.resources.storage.capacity_kg,
      operatingBudgetInr: Math.round(farm.resources.operating_budget_paise / 100),
    }
  }
  const presetCropNames = new Set(preset.record.crops.map(c => c.name.toLowerCase()))
  const matchedIds = farm.crops
    .filter(c => presetCropNames.has(c.name.toLowerCase()))
    .map(c => c.id)
  return {
    name: `${preset.name} (Custom)`,
    strategy: preset.strategy,
    asOf: today,
    through: maxCropEnd >= today ? maxCropEnd : addDays(today, 7),
    cropIds: matchedIds.length > 0 ? matchedIds : farm.crops.map(c => c.id),
    workers: preset.record.resources.workers,
    truckKgPerDay: preset.record.resources.truck_kg_per_day,
    storageCapacityKg: preset.record.resources.storage.capacity_kg,
    operatingBudgetInr: Math.round(preset.record.operating_budget_paise / 100),
  }
}

export function GeneratePlanPanel({
  farm,
  draft,
  onChangeDraft,
  onPlanGenerated,
  onSelectExistingPlan,
}: {
  farm: Farm
  draft: PlanDraftConfig
  onChangeDraft: (next: PlanDraftConfig) => void
  onPlanGenerated: (res: GeneratePlanResponse) => void
  onSelectExistingPlan: (record: SavedPlanRecord) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [duplicateInfo, setDuplicateInfo] = useState<{
    message: string
    existing: SavedPlanRecord
  } | null>(null)

  function toggleCrop(cropId: string) {
    const exists = draft.cropIds.includes(cropId)
    const nextIds = exists
      ? draft.cropIds.filter(id => id !== cropId)
      : [...draft.cropIds, cropId]
    onChangeDraft({ ...draft, cropIds: nextIds })
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!draft.cropIds.length) {
      setError("Select at least one crop lot before generating a plan.")
      return
    }
    setBusy(true)
    setError("")
    setDuplicateInfo(null)
    try {
      const res = await liveApi.generatePlan({
        farm_id: farm.id,
        as_of: draft.asOf,
        through: draft.through,
        name: draft.name.trim() || undefined,
        strategy: draft.strategy,
        crop_ids: draft.cropIds,
        workers: draft.workers,
        truck_kg_per_day: draft.truckKgPerDay,
        storage_capacity_kg: draft.storageCapacityKg,
        operating_budget_paise: Math.max(0, Math.round(draft.operatingBudgetInr * 100)),
      })
      if (res.duplicate && res.existing_plan) {
        setDuplicateInfo({
          message:
            res.message ??
            `An equivalent plan ('${res.existing_plan.name}') already exists in your saved plans.`,
          existing: res.existing_plan,
        })
      } else {
        onPlanGenerated(res)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate harvest plan.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card title="Generate & save a new harvest plan">
      <form className="hc-generate-form" onSubmit={e => void handleSubmit(e)}>
        <div className="hc-saved-filters">
          <Field label="Plan name (optional)">
            <input
              type="text"
              value={draft.name}
              onChange={e => onChangeDraft({ ...draft, name: e.target.value })}
              placeholder="Auto-named from strategy if blank"
              maxLength={120}
            />
          </Field>

          <Field label="Strategy">
            <select
              value={draft.strategy}
              onChange={e => onChangeDraft({ ...draft, strategy: e.target.value })}
            >
              {STRATEGY_OPTIONS.map(opt => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </Field>

          <Field label="Start date">
            <input
              type="date"
              value={draft.asOf}
              onChange={e => onChangeDraft({ ...draft, asOf: e.target.value })}
            />
          </Field>

          <Field label="End date">
            <input
              type="date"
              value={draft.through}
              min={draft.asOf}
              onChange={e => onChangeDraft({ ...draft, through: e.target.value })}
            />
          </Field>
        </div>

        <div className="hc-saved-filters">
          <Field label="Operating budget (INR)">
            <input
              type="number"
              min={0}
              step={500}
              value={draft.operatingBudgetInr}
              onChange={e => onChangeDraft({ ...draft, operatingBudgetInr: Number(e.target.value) || 0 })}
            />
          </Field>
          <Field label="Workers">
            <input
              type="number"
              min={0}
              value={draft.workers}
              onChange={e => onChangeDraft({ ...draft, workers: Math.max(0, Number(e.target.value) || 0) })}
            />
          </Field>
          <Field label="Truck capacity (kg/day)">
            <input
              type="number"
              min={0}
              step={50}
              value={draft.truckKgPerDay}
              onChange={e => onChangeDraft({ ...draft, truckKgPerDay: Math.max(0, Number(e.target.value) || 0) })}
            />
          </Field>
          <Field label="Storage capacity (kg)">
            <input
              type="number"
              min={0}
              step={50}
              value={draft.storageCapacityKg}
              onChange={e => onChangeDraft({ ...draft, storageCapacityKg: Math.max(0, Number(e.target.value) || 0) })}
            />
          </Field>
        </div>

        {farm.crops.length > 0 && (
          <div className="hc-generate-crops">
            <span className="hc-field-label">Crops included in this plan:</span>
            <div className="hc-crop-chip-row">
              {farm.crops.map(crop => {
                const active = draft.cropIds.includes(crop.id)
                return (
                  <button
                    key={crop.id}
                    type="button"
                    className={"hc-crop-chip" + (active ? " is-selected" : "")}
                    aria-pressed={active}
                    onClick={() => toggleCrop(crop.id)}
                  >
                    {crop.name} ({crop.quantity_kg} kg)
                  </button>
                )
              })}
            </div>
          </div>
        )}

        <div className="actions">
          <Button type="submit" disabled={busy || !farm.crops.length}>
            {busy ? (
              <>
                <Loader2 size={15} className="spin" /> Optimizing &amp; saving…
              </>
            ) : (
              <>
                <Sparkles size={15} /> Generate &amp; save new plan
              </>
            )}
          </Button>
          {!farm.crops.length && (
            <span className="muted">Add at least one crop on My Farm before generating a plan.</span>
          )}
        </div>

        {duplicateInfo && (
          <div className="notice hc-duplicate-notice" role="status">
            <AlertCircle size={16} />
            <div>
              <strong>Equivalent plan already exists</strong>
              <p>{duplicateInfo.message}</p>
            </div>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                onSelectExistingPlan(duplicateInfo.existing)
                setDuplicateInfo(null)
              }}
            >
              Load existing plan
            </Button>
          </div>
        )}

        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </form>
    </Card>
  )
}
