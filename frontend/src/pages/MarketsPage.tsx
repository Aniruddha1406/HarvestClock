import { RefreshCw, Store, MapPin, AlertTriangle } from "lucide-react"
import { Card, Empty } from "../components/shared"
import { Button } from "../components/ui/button"
import { Reveal } from "../components/visuals"
import { dateLabel, money, type Crop, type DataMode, type Markets } from "../services/api"

export interface FeedState<T> {
  data: T | null
  loading: boolean
  error: string | null
  unavailable: boolean
  lastUpdated: string | null
}

export function MarketsPage({
  mode,
  crops,
  feed,
  today,
  onRefresh,
}: {
  mode: DataMode
  crops: Crop[]
  feed: FeedState<Markets>
  today: string
  onRefresh: () => void
}) {
  const markets = feed.data
  const isStale = Boolean(markets && markets.as_of < today)
  const cropName = (id: string) => crops.find(c => c.id === id)?.name ?? id

  return (
    <div className="page-stack">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="status-dot" /> {mode === "live" ? "REAL DATA MODE" : "DEMO MODE"}
          </p>
          <h1>Markets</h1>
          <p className="muted">
            Dated market prices, transport costs and demand.
            {markets && <> · Source: <strong>{markets.markets.map(m => m.source).filter((v, i, a) => a.indexOf(v) === i).join(", ") || mode}</strong> · As of {dateLabel(markets.as_of)}</>}
            {feed.lastUpdated && <> · Updated {feed.lastUpdated}</>}
          </p>
        </div>
        {mode === "live" && (
          <Button variant="outline" onClick={onRefresh} disabled={feed.loading}>
            <RefreshCw size={15} /> {feed.loading ? "Refreshing…" : "Refresh markets"}
          </Button>
        )}
      </Reveal>

      {isStale && (
        <div className="notice" role="status">
          <AlertTriangle size={15} /> Market feed is from {dateLabel(markets!.as_of)} (stale relative to {today}).
        </div>
      )}

      {feed.loading && !markets ? (
        <Card>
          <div className="loading" role="status">
            <span className="spinner" /> Loading market prices…
          </div>
        </Card>
      ) : feed.error ? (
        <Card>
          <Empty title={feed.unavailable ? "Market service unavailable" : "Could not load markets"}>
            <p role="alert" className="error">{feed.error}</p>
            {mode === "live" && (
              <Button variant="outline" onClick={onRefresh}>
                Retry
              </Button>
            )}
          </Empty>
        </Card>
      ) : !markets || !markets.markets.length ? (
        <Card>
          <Empty title="No market data available">
            <p>Connect a farm to view regional market quotes.</p>
          </Empty>
        </Card>
      ) : (
        <div className="crop-collection">
          {markets.markets.map(m => (
            <Card key={m.id} title={m.name}>
              <p className="muted">
                <MapPin size={14} /> Source: {m.source} · {m.quotes.length} quotes
              </p>
              <div className="review-list">
                {m.quotes.map(q => (
                  <div key={`${m.id}-${q.crop_id}-${q.day}`}>
                    <span>
                      <Store size={14} /> {cropName(q.crop_id)} · {dateLabel(q.day)}
                    </span>
                    <strong>
                      {money(q.price_paise_per_kg)}/kg · {q.demand_kg.toLocaleString("en-IN")} kg demand
                    </strong>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
