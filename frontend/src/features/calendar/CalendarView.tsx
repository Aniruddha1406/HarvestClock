import { useCallback, useState } from "react"
import { Card, Empty } from "../../components/shared"
import type { components } from "../../types/api"
import {
  liveApi,
  type GeneratePlanResponse,
  type OptimizationResult,
  type SavedPlanRecord,
  type Snapshot,
} from "../../services/api"
import { DemoPlansSection } from "./DemoPlansSection"
import { type DemoPlanPreset } from "./demoPlansData"
import { GeneratePlanPanel } from "./GeneratePlanPanel"
import { buildDraftFromFarm, type PlanDraftConfig } from "./planDraft"
import { HarvestCalendar } from "./HarvestCalendar"
import { MultiPlanComparison } from "./MultiPlanComparison"
import { SavedPlansPanel } from "./SavedPlansPanel"
import "./calendar.css"

type CalendarViewProps = {
  connected?: boolean
  snapshot: Snapshot
  result: components["schemas"]["OptimizationResult"] | null
  markets?: components["schemas"]["Markets"]
  weather?: components["schemas"]["WeatherForecast"]
  today: string
  stale: boolean
  onSelectPlan?: (result: OptimizationResult, stale: boolean) => void
  onPlanDeleted?: (planId: string) => void
}

export function CalendarView({
  snapshot,
  connected = true,
  result,
  markets,
  weather,
  today,
  stale,
  onSelectPlan,
  onPlanDeleted,
}: CalendarViewProps) {
  const farm = snapshot.farm
  const [retrievedRecord, setRetrievedRecord] = useState<SavedPlanRecord | null>(null)
  const [inspectedDemo, setInspectedDemo] = useState<DemoPlanPreset | null>(null)
  const [compareRecords, setCompareRecords] = useState<SavedPlanRecord[]>([])
  const [showComparison, setShowComparison] = useState(false)
  const [refreshTrigger, setRefreshTrigger] = useState(0)
  const [approveError, setApproveError] = useState("")
  const [carryoverNotice, setCarryoverNotice] = useState("")
  const [planDraft, setPlanDraft] = useState<PlanDraftConfig>(() =>
    buildDraftFromFarm(farm, today),
  )

  const activeRecord =
    retrievedRecord?.farm_id === farm.id && retrievedRecord.plan_id === result?.plan.id
      ? retrievedRecord
      : null

  const activeDemoRecord = inspectedDemo?.record ?? null
  const currentResult = activeDemoRecord
    ? {
        plan: activeDemoRecord.plan,
        explanation: activeDemoRecord.explanation,
        warnings: activeDemoRecord.warnings,
      }
    : result?.plan.farm_id === farm.id
      ? result
      : null

  const currentMarkets = markets?.farm_id === farm.id ? markets : { farm_id: farm.id, as_of: "", markets: [] }
  const currentWeather = weather?.farm_id === farm.id ? weather : undefined

  const displayFarm = activeDemoRecord
    ? { ...farm, crops: activeDemoRecord.crops, resources: activeDemoRecord.resources }
    : activeRecord
      ? { ...farm, crops: activeRecord.crops, resources: activeRecord.resources }
      : farm

  function handleRetrievePlan(record: SavedPlanRecord) {
    setApproveError("")
    setInspectedDemo(null)
    setRetrievedRecord(record)
    onSelectPlan?.(
      {
        plan: record.plan,
        explanation: record.explanation,
        warnings: record.warnings,
      },
      false,
    )
  }

  function handlePlanGenerated(res: GeneratePlanResponse) {
    if (res.saved_plan) {
      setInspectedDemo(null)
      setRetrievedRecord(res.saved_plan)
      setRefreshTrigger(n => n + 1)
    }
    onSelectPlan?.(res.result, false)
  }

  function handleInspectDemo(preset: DemoPlanPreset) {
    setApproveError("")
    setInspectedDemo(preset)
  }

  function handleUseDemoAsStartingPoint(preset: DemoPlanPreset) {
    setPlanDraft(buildDraftFromFarm(farm, today, preset))
  }

  function handleToggleCompare(record: SavedPlanRecord) {
    setCompareRecords(prev => {
      const exists = prev.some(r => r.plan_id === record.plan_id)
      if (exists) return prev.filter(r => r.plan_id !== record.plan_id)
      if (prev.length >= 3) return prev
      return [...prev, record]
    })
  }

  function openComparison() {
    setShowComparison(true)
    requestAnimationFrame(() => {
      document.getElementById("hc-comparison-panel")?.scrollIntoView({ behavior: "smooth", block: "start" })
    })
  }

  function clearComparison() {
    setCompareRecords([])
    setShowComparison(false)
  }

  const handlePlansLoaded = useCallback((loaded: SavedPlanRecord[]) => {
    const byId = new Map(loaded.map(p => [p.plan_id, p]))
    setCompareRecords(prev => prev.map(item => byId.get(item.plan_id) ?? item))
  }, [])

  function handlePlanDeleted(planId: string) {
    setCompareRecords(prev => prev.filter(item => item.plan_id !== planId))
    if (retrievedRecord?.plan_id === planId) setRetrievedRecord(null)
    onPlanDeleted?.(planId)
  }

  async function handleCarryover(day: string, actualHarvestKg: Record<string, number>) {
    if (!currentResult || activeDemoRecord) return
    setApproveError("")
    setCarryoverNotice("")
    const res = await liveApi.carryoverPlan(currentResult.plan.id, {
      farm_id: farm.id,
      day,
      actual_harvest_kg: actualHarvestKg,
      through: activeRecord?.through ?? planDraft.through,
    })
    setInspectedDemo(null)
    setRetrievedRecord(res.saved_plan)
    setRefreshTrigger(n => n + 1)
    onSelectPlan?.(res.result, false)
    const totalMoved = Object.values(res.rescheduled_kg).reduce((sum, kg) => sum + kg, 0)
    setCarryoverNotice(
      totalMoved > 0
        ? `Rescheduled ${totalMoved.toLocaleString("en-IN")} kg of unfinished harvest from ${day} into "${res.saved_plan.name}".`
        : `Recorded harvest completion for ${day} in "${res.saved_plan.name}".`,
    )
  }

  async function handleApproveActivePlan(planId: string) {
    if (activeDemoRecord) return
    setApproveError("")
    try {
      const approved = await liveApi.approvePlan(planId, farm.id)
      const base = currentResult ?? {
        plan: approved,
        explanation: { generator: "rules", summary: "Saved harvest plan.", reasons: ["Approved by farmer."], assumptions: [] },
        warnings: [],
      }
      const nextResult: OptimizationResult = { ...base, plan: approved }
      if (retrievedRecord?.plan_id === planId) {
        setRetrievedRecord({ ...retrievedRecord, status: "approved", plan: approved })
      }
      onSelectPlan?.(nextResult, stale)
      setRefreshTrigger(n => n + 1)
    } catch (err) {
      setApproveError(err instanceof Error ? err.message : "Could not approve plan.")
    }
  }

  const compareIds = compareRecords.map(r => r.plan_id)

  return (
    <div className="page-stack hc-calendar-page">
      <header className="hc-calendar-page-heading">
        <div>
          <p className="eyebrow">Every crop has a window</p>
          <h1>Harvest Calendar</h1>
          <p className="muted">Explore sample strategies, generate custom plans, and compare saved schedules.</p>
        </div>
        <span className={`badge ${currentResult?.plan.source === "demo" ? "badge-amber" : ""}`}>
          {activeDemoRecord
            ? `Sample demo plan · ${activeDemoRecord.name}`
            : currentResult
              ? currentResult.plan.source === "demo"
                ? "Synthetic demo plan"
                : currentResult.plan.status
              : "Plan unavailable"}
        </span>
      </header>

      <DemoPlansSection
        activePlanId={activeDemoRecord?.plan_id ?? null}
        compareIds={compareIds}
        onToggleCompare={handleToggleCompare}
        onInspectDemo={handleInspectDemo}
        onUseAsStartingPoint={handleUseDemoAsStartingPoint}
        onCompareSelected={openComparison}
        onClearCompare={clearComparison}
      />

      {connected && <GeneratePlanPanel
        farm={farm}
        draft={planDraft}
        onChangeDraft={setPlanDraft}
        onPlanGenerated={handlePlanGenerated}
        onSelectExistingPlan={handleRetrievePlan}
      />}

      {connected && <SavedPlansPanel
        farmId={farm.id}
        activePlanId={activeDemoRecord ? null : (currentResult?.plan.id ?? null)}
        activePlanStatus={activeDemoRecord ? null : (currentResult?.plan.status ?? null)}
        stale={stale}
        refreshTrigger={refreshTrigger}
        compareIds={compareIds}
        onToggleCompare={handleToggleCompare}
        onRetrievePlan={handleRetrievePlan}
        onApproveActivePlan={handleApproveActivePlan}
        onComparePlans={openComparison}
        onClearCompare={clearComparison}
        onPlansLoaded={handlePlansLoaded}
        onPlanDeleted={handlePlanDeleted}
      />}

      {approveError && <p role="alert" className="error">{approveError}</p>}

      {showComparison && compareRecords.length >= 2 && (
        <MultiPlanComparison
          plans={compareRecords}
          onClose={() => setShowComparison(false)}
        />
      )}

      {activeDemoRecord && (
        <p className="notice" role="status">
          Inspecting sample demo plan: <strong>{activeDemoRecord.name}</strong>. This sample is not saved in your personal history.
        </p>
      )}

      {currentResult && stale && !activeRecord && !activeDemoRecord && (
        <p className="notice" role="status">
          Stale plan. This schedule may predate the current farm inputs. Generate a fresh plan before approval.
        </p>
      )}

      {carryoverNotice && (
        <p className="notice" role="status">
          {carryoverNotice}
        </p>
      )}

      {currentResult ? (
        <HarvestCalendar
          key={currentResult.plan.id}
          result={currentResult}
          farm={displayFarm}
          markets={currentMarkets}
          weather={currentWeather}
          startDate={activeDemoRecord?.as_of ?? activeRecord?.as_of ?? undefined}
          onCarryover={activeDemoRecord ? undefined : handleCarryover}
        />
      ) : (
        <Card>
          <Empty title="No optimizer result selected">
            <p>Inspect a demo plan, generate a new plan, or retrieve a saved plan above.</p>
          </Empty>
        </Card>
      )}
    </div>
  )
}
