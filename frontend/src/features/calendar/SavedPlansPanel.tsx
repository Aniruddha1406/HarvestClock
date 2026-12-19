import { useCallback, useEffect, useMemo, useState } from "react"
import { ArrowDownUp, CheckCircle2, GitCompareArrows, Loader2, RefreshCw, Search, Trash2 } from "lucide-react"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { liveApi, money, type SavedPlanRecord } from "../../services/api"

type SortOption = "newest" | "oldest" | "net_desc" | "net_asc"

function formatDateTimeIst(iso: string): string {
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return iso
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }).format(parsed)
}

export function SavedPlansPanel({
  farmId,
  activePlanId,
  activePlanStatus,
  stale,
  refreshTrigger,
  compareIds,
  onToggleCompare,
  onRetrievePlan,
  onApproveActivePlan,
  onComparePlans,
  onClearCompare,
  onPlansLoaded,
  onPlanDeleted,
}: {
  farmId: string
  activePlanId: string | null
  activePlanStatus: "draft" | "approved" | null
  stale: boolean
  refreshTrigger: number
  compareIds: string[]
  onToggleCompare: (record: SavedPlanRecord) => void
  onRetrievePlan: (record: SavedPlanRecord) => void
  onApproveActivePlan: (planId: string) => Promise<void>
  onComparePlans: () => void
  onClearCompare?: () => void
  onPlansLoaded?: (plans: SavedPlanRecord[]) => void
  onPlanDeleted?: (planId: string) => void
}) {
  const [plans, setPlans] = useState<SavedPlanRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [retrieving, setRetrieving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const [error, setError] = useState("")
  const [search, setSearch] = useState("")
  const [sortBy, setSortBy] = useState<SortOption>("newest")
  const [selectedId, setSelectedId] = useState<string>(activePlanId ?? "")

  const fetchPlans = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      const res = await liveApi.listPlans(farmId)
      setPlans(res.plans)
      onPlansLoaded?.(res.plans)
      setSelectedId(prev =>
        prev && res.plans.some(p => p.plan_id === prev)
          ? prev
          : (activePlanId && res.plans.some(p => p.plan_id === activePlanId)
              ? activePlanId
              : (res.plans[0]?.plan_id ?? "")),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load saved plans.")
    } finally {
      setLoading(false)
    }
  }, [farmId, activePlanId, onPlansLoaded])

  useEffect(() => {
    let active = true
    liveApi
      .listPlans(farmId)
      .then(res => {
        if (!active) return
        setError("")
        setPlans(res.plans)
        onPlansLoaded?.(res.plans)
        setSelectedId(prev =>
          prev && res.plans.some(p => p.plan_id === prev)
            ? prev
            : (activePlanId && res.plans.some(p => p.plan_id === activePlanId)
                ? activePlanId
                : (res.plans[0]?.plan_id ?? "")),
        )
      })
      .catch(err => {
        if (!active) return
        setError(err instanceof Error ? err.message : "Could not load saved plans.")
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [farmId, activePlanId, refreshTrigger, onPlansLoaded])

  const filteredPlans = useMemo(() => {
    const q = search.trim().toLowerCase()
    const matching = q
      ? plans.filter(p => {
          const cropNames = p.crops.map(c => c.name.toLowerCase()).join(" ")
          return (
            p.name.toLowerCase().includes(q) ||
            p.plan_id.toLowerCase().includes(q) ||
            p.status.toLowerCase().includes(q) ||
            cropNames.includes(q)
          )
        })
      : [...plans]

    matching.sort((a, b) => {
      if (sortBy === "newest") return b.created_at.localeCompare(a.created_at) || b.plan_id.localeCompare(a.plan_id)
      if (sortBy === "oldest") return a.created_at.localeCompare(b.created_at) || a.plan_id.localeCompare(b.plan_id)
      if (sortBy === "net_desc") return b.totals.net_paise - a.totals.net_paise
      return a.totals.net_paise - b.totals.net_paise
    })
    return matching
  }, [plans, search, sortBy])

  async function handleDelete(planId: string) {
    setDeletingId(planId)
    setError("")
    try {
      await liveApi.deletePlan(planId, farmId)
      setPlans(prev => {
        const next = prev.filter(p => p.plan_id !== planId)
        onPlansLoaded?.(next)
        return next
      })
      setSelectedId(prev => (prev === planId ? "" : prev))
      setConfirmDeleteId(null)
      onPlanDeleted?.(planId)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the plan.")
    } finally {
      setDeletingId(null)
    }
  }

  async function handleRetrieve(planId: string) {
    if (!planId) return
    setRetrieving(true)
    setError("")
    try {
      const record = await liveApi.getPlanDetail(planId, farmId)
      setSelectedId(record.plan_id)
      onRetrievePlan(record)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not retrieve the selected plan.")
    } finally {
      setRetrieving(false)
    }
  }

  return (
    <Card title="My saved harvest plans">
      <div className="hc-saved-toolbar">
        <div className="hc-saved-filters">
          <Field label="Search plans">
            <div className="hc-input-icon">
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Name, plan ID, crop, status…"
                aria-label="Search saved plans"
              />
            </div>
          </Field>

          <Field label="Sort by">
            <div className="hc-input-icon">
              <ArrowDownUp size={15} aria-hidden="true" />
              <select
                value={sortBy}
                onChange={e => setSortBy(e.target.value as SortOption)}
                aria-label="Sort saved plans"
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
                <option value="net_desc">Highest net return</option>
                <option value="net_asc">Lowest net return</option>
              </select>
            </div>
          </Field>

          <Field label="Select saved plan">
            <select
              value={selectedId}
              onChange={e => setSelectedId(e.target.value)}
              disabled={!filteredPlans.length || loading}
              aria-label="Select saved plan"
            >
              {filteredPlans.length === 0 ? (
                <option value="">No matching plans</option>
              ) : (
                filteredPlans.map(p => (
                  <option key={p.plan_id} value={p.plan_id}>
                    {p.name} ({p.plan_id.slice(0, 8)}) · {money(p.totals.net_paise)} · {p.status}
                  </option>
                ))
              )}
            </select>
          </Field>
        </div>

        <div className="actions hc-saved-actions">
          <Button
            type="button"
            variant="outline"
            onClick={() => void handleRetrieve(selectedId)}
            disabled={!selectedId || retrieving || loading}
          >
            {retrieving ? <Loader2 size={15} className="spin" /> : null}
            Retrieve plan
          </Button>
          {activePlanId && activePlanStatus === "draft" && (
            <Button
              type="button"
              disabled={retrieving || stale}
              onClick={() => void onApproveActivePlan(activePlanId)}
            >
              <CheckCircle2 size={15} /> Approve active plan
            </Button>
          )}
          <Button
            type="button"
            variant="outline"
            onClick={onComparePlans}
            disabled={compareIds.length < 2}
          >
            <GitCompareArrows size={15} />
            Compare selected ({compareIds.length}/3)
          </Button>
          {compareIds.length > 0 && onClearCompare && (
            <Button type="button" variant="ghost" onClick={onClearCompare}>
              Clear compare
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            onClick={() => void fetchPlans()}
            disabled={loading}
            aria-label="Refresh saved plans"
          >
            <RefreshCw size={15} />
          </Button>
        </div>
      </div>

      {error && (
        <div className="hc-saved-error" role="alert">
          <span>{error}</span>
          <Button type="button" variant="ghost" onClick={() => void fetchPlans()}>
            Retry
          </Button>
        </div>
      )}

      {loading ? (
        <p role="status" className="muted">
          <Loader2 size={15} className="spin" /> Loading saved harvest plans…
        </p>
      ) : filteredPlans.length === 0 ? (
        <Empty title={plans.length === 0 ? "No saved harvest plans yet" : "No plans match your search"}>
          <p>
            {plans.length === 0
              ? "No saved harvest plans yet. Explore demo plans or generate your first harvest plan."
              : "Try clearing the search filter."}
          </p>
        </Empty>
      ) : (
        <div className="hc-saved-table-wrap">
          <table className="hc-saved-table">
            <thead>
              <tr>
                <th>Compare</th>
                <th>Plan name / ID</th>
                <th>Created</th>
                <th>Crops</th>
                <th>Est. net return</th>
                <th>Operating budget</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredPlans.map(record => {
                const isActive = record.plan_id === activePlanId
                const isChecked = compareIds.includes(record.plan_id)
                return (
                  <tr
                    key={record.plan_id}
                    className={isActive ? "is-active-plan" : ""}
                    aria-current={isActive ? "true" : undefined}
                  >
                    <td>
                      <input
                        type="checkbox"
                        checked={isChecked}
                        disabled={!isChecked && compareIds.length >= 3}
                        onChange={() => onToggleCompare(record)}
                        aria-label={`Select ${record.name} for comparison`}
                      />
                    </td>
                    <td>
                      <div className="hc-plan-name-cell">
                        <strong>{record.name}</strong>
                        <code className="hc-plan-id-code">{record.plan_id}</code>
                        {isActive && <span className="badge badge-green">Currently selected</span>}
                      </div>
                    </td>
                    <td>{formatDateTimeIst(record.created_at)}</td>
                    <td
                      className="hc-crops-cell"
                      title={record.crops.map(c => c.name).join(", ") || "—"}
                    >
                      {record.crop_count} ({record.crops.map(c => c.name).join(", ") || "—"})
                    </td>
                    <td><strong>{money(record.totals.net_paise)}</strong></td>
                    <td>{money(record.operating_budget_paise)}</td>
                    <td>
                      <span className={"badge " + (record.status === "approved" ? "badge-green" : "badge-amber")}>
                        {record.status}
                      </span>
                    </td>
                    <td>
                      <div className="hc-row-actions">
                        <Button
                          type="button"
                          variant={isActive ? "ghost" : "outline"}
                          disabled={retrieving || deletingId === record.plan_id}
                          onClick={() => void handleRetrieve(record.plan_id)}
                        >
                          {isActive ? "Reload" : "Retrieve"}
                        </Button>
                        {confirmDeleteId === record.plan_id ? (
                          <>
                            <Button
                              type="button"
                              variant="destructive"
                              disabled={deletingId === record.plan_id}
                              onClick={() => void handleDelete(record.plan_id)}
                            >
                              {deletingId === record.plan_id ? "Deleting…" : "Confirm"}
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              disabled={deletingId === record.plan_id}
                              onClick={() => setConfirmDeleteId(null)}
                            >
                              Cancel
                            </Button>
                          </>
                        ) : (
                          <Button
                            type="button"
                            variant="ghost"
                            aria-label={`Delete ${record.name}`}
                            disabled={retrieving || deletingId !== null}
                            onClick={() => setConfirmDeleteId(record.plan_id)}
                          >
                            <Trash2 size={15} />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
