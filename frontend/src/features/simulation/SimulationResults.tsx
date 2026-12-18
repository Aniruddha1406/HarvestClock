import { AlertTriangle, Award, CheckCircle2, Info, Sparkles } from "lucide-react"
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Card } from "../../components/shared"
import { dateLabel, money, type Simulation } from "../../services/api"

const STRATEGIES = [
  {
    key: "harvest_now" as const,
    label: "Harvest Now",
    shortDesc: "Pick and sell on your starting date with no overnight storage.",
  },
  {
    key: "wait" as const,
    label: "Wait",
    shortDesc: "Leave the crop in the field until the comparison date, then pick and sell.",
  },
  {
    key: "store" as const,
    label: "Harvest & Store",
    shortDesc: "Pick on your starting date, keep in cold storage, and sell on the comparison date.",
  },
] as const

const inrExact = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
})

function formatInr(paise: number): string {
  return inrExact.format(Math.round(paise / 100))
}

export function SimulationResults({
  result,
  cropName,
  marketName,
}: {
  result: Simulation
  cropName: string
  marketName: string
}) {
  const feasibleOptions = STRATEGIES.flatMap(s => {
    const item = result[s.key]
    return item.status === "feasible"
      ? [{ ...s, revenue: item.revenue_paise, cost: item.cost_paise, net: item.net_paise }]
      : []
  }).sort((a, b) => b.net - a.net)

  const best = feasibleOptions[0] ?? null
  const runnerUp = feasibleOptions[1] ?? null
  const leadPaise = best && runnerUp ? best.net - runnerUp.net : null

  return (
    <div className="sim-results-stack">
      <div className="sim-summary-banner" role="region" aria-label="Simulation summary">
        <div className="sim-summary-head">
          <span className={"badge " + (result.source === "demo" ? "badge-amber" : "badge-green")}>
            {result.source === "demo"
              ? "Sample demonstration data (not live mandi prices)"
              : "Live farm & market data"}
          </span>
          {result.request.expected_price_paise_per_kg != null && (
            <span className="badge badge-amber">
              Farmer-provided price estimate (₹{(result.request.expected_price_paise_per_kg / 100).toLocaleString("en-IN")}/kg)
            </span>
          )}
          <span className="muted">
            {cropName} · {marketName} · {dateLabel(result.request.as_of)} vs {dateLabel(result.request.compare_day)}
          </span>
        </div>

        {best ? (
          <div className="sim-summary-body">
            <Sparkles size={20} className="sim-summary-icon" aria-hidden="true" />
            <div>
              <h3>
                {best.label} is your best option ({formatInr(best.net)} estimated net earnings)
              </h3>
              <p>
                {runnerUp && leadPaise !== null && leadPaise > 0
                  ? `${best.label} earns ${formatInr(leadPaise)} more than ${runnerUp.label} (${formatInr(runnerUp.net)}) based on the selected market price, farm labour, transport, and storage costs.`
                  : runnerUp && leadPaise === 0
                    ? `${best.label} and ${runnerUp.label} earn the same estimated net return (${formatInr(best.net)}).`
                    : `${best.label} is the only feasible option under your current farm and market limits.`}
              </p>
            </div>
          </div>
        ) : (
          <div className="sim-summary-body is-infeasible">
            <AlertTriangle size={20} aria-hidden="true" />
            <div>
              <h3>None of the three options fit your current limits</h3>
              <p>
                Check the reasons on each card below. Try lowering the test quantity (kg), adding workers,
                entering an expected market price, or choosing dates inside the crop&apos;s harvest window.
              </p>
            </div>
          </div>
        )}
      </div>

      <div className="simulation-cards">
        {STRATEGIES.map(strategy => {
          const item = result[strategy.key]
          const isBest = best?.key === strategy.key
          const isFeasible = item.status === "feasible"
          return (
            <Card
              key={strategy.key}
              className={
                "sim-strategy-card" +
                (isBest ? " is-best-option" : "") +
                (!isFeasible ? " is-infeasible-card" : "")
              }
            >
              <div className="sim-card-header">
                <h2>{strategy.label}</h2>
                {isBest ? (
                  <span className="sim-best-badge">
                    <Award size={14} aria-hidden="true" /> Best Option
                  </span>
                ) : isFeasible ? (
                  <span className="badge badge-green">
                    <CheckCircle2 size={13} aria-hidden="true" /> Feasible
                  </span>
                ) : (
                  <span className="badge badge-amber">Not possible</span>
                )}
              </div>

              <p className="muted sim-card-desc">{strategy.shortDesc}</p>

              {item.status === "feasible" ? (
                <dl className="sim-card-metrics">
                  <div>
                    <dt>Estimated net earnings</dt>
                    <dd className="simulation-net">{formatInr(item.net_paise)}</dd>
                  </div>
                  <div>
                    <dt>Gross sale revenue</dt>
                    <dd>{formatInr(item.revenue_paise)}</dd>
                  </div>
                  <div>
                    <dt>Handling, storage &amp; weather losses</dt>
                    <dd>{formatInr(item.cost_paise)}</dd>
                  </div>
                </dl>
              ) : (
                <div className="sim-infeasible-box" role="status">
                  <strong>Why this option isn&apos;t possible:</strong>
                  <p>{item.reason}</p>
                </div>
              )}
            </Card>
          )
        })}
      </div>

      {feasibleOptions.length > 0 && (
        <Card title="Estimated net earnings comparison">
          <div
            className="simulation-chart"
            role="img"
            aria-label="Estimated net earnings comparison across feasible options"
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={feasibleOptions} margin={{ top: 10, right: 16, bottom: 4, left: 4 }}>
                <CartesianGrid stroke="#e7e8dc" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 12, fill: "#142e25" }} axisLine={false} tickLine={false} />
                <YAxis
                  width={80}
                  tickFormatter={value => money(Number(value))}
                  tick={{ fontSize: 11, fill: "#637366" }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip formatter={value => formatInr(Number(value))} />
                <Bar
                  dataKey="net"
                  name="Estimated net earnings"
                  fill="#397358"
                  radius={[6, 6, 0, 0]}
                  maxBarSize={72}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      <Card title="How this comparison was calculated">
        <p className="sim-expl-summary">{result.explanation.summary}</p>
        <ul className="sim-expl-list">
          {result.explanation.reasons.map((reason, idx) => (
            <li key={idx}>{reason}</li>
          ))}
        </ul>
        {result.explanation.assumptions.length > 0 && (
          <div className="sim-assumptions">
            <h3>
              <Info size={15} aria-hidden="true" /> Important notes &amp; assumptions
            </h3>
            <ul>
              {result.explanation.assumptions.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}
      </Card>
    </div>
  )
}
