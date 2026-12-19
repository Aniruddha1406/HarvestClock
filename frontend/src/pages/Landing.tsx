import { Link } from "react-router-dom"
import {
  ArrowRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  CloudFog,
  Droplets,
  Leaf,
  MapPin,
  Route,
  Snowflake,
  Sunrise,
  Thermometer,
} from "lucide-react"
import { Brand } from "../components/shared"
import { Button } from "../components/ui/button"
import { CropPhoto, Reveal } from "../components/visuals"
import { dateLabel, money, type Farm } from "../services/api"
import type { Intelligence } from "../services/weatherPlaces"
import "./landing.css"

const WINTER_CROPS = [
  {
    name: "Mustard",
    image: "/images/mustard.jpg",
    note: "Golden Rabi oilseed sensitive to frost during flowering and pod fill.",
  },
  {
    name: "Wheat",
    image: "/images/wheat.jpg",
    note: "Staple winter grain needing timely crown-root irrigation and care.",
  },
  {
    name: "Potato",
    image: "/images/potato.webp",
    note: "High-value tuber requiring steady soil moisture and cold-night protection.",
  },
  {
    name: "Peas",
    image: "/images/peas.webp",
    note: "Cool-season pods with tight harvest windows and responsive mandi prices.",
  },
  {
    name: "Cauliflower",
    image: "/images/cauliflower.webp",
    note: "Curd-stage winter vegetable sensitive to dense fog and excess wetness.",
  },
  {
    name: "Spinach",
    image: "/images/spinach.jpg",
    note: "Fast-growing leafy green suited to light, frequent morning watering.",
  },
] as const

const WINTER_CHECKLIST = [
  { icon: Snowflake, text: "Monitor frost-sensitive crops before cold, clear nights." },
  { icon: Droplets, text: "Check soil moisture before scheduling morning irrigation." },
  { icon: CloudFog, text: "Avoid spraying during dense fog or unsuitable weather." },
  { icon: Thermometer, text: "Track shifting day–night temperatures across harvest windows." },
] as const

export function Landing({
  demo,
  busy,
  error,
  preview,
  data,
  signedIn,
}: {
  demo: () => void
  busy: boolean
  error: string
  preview: Farm | null
  data: Intelligence | null
  signedIn?: boolean
}) {
  const firstDay = data?.weather?.days?.[0]
  const isDemoWeather = !data?.weather || data.weather.source === "demo"
  const frostPct = firstDay?.frost_risk_pct ?? 25
  const frostLabel = frostPct >= 50 ? "High" : frostPct >= 25 ? "Medium" : "Low"
  const dewLabel = firstDay ? (firstDay.min_temp_c <= 8 ? "High" : firstDay.min_temp_c <= 13 ? "Moderate" : "Low") : "Moderate"
  const announcementText =
    firstDay && firstDay.frost_risk_pct >= 40
      ? "Winter advisory: Cold mornings ahead. Plan field activities and frost-sensitive harvests carefully."
      : "Winter season is here. Dense fog can affect spraying and harvesting — make every farming decision count."

  return (
    <div className="landing wl-page">
      <div className="wl-announcement" role="status">
        <Snowflake size={14} aria-hidden="true" />
        <span>{announcementText}</span>
      </div>

      <header className="public-header">
        <Link to="/" aria-label="RituSarthi home">
          <Brand />
        </Link>
        <nav aria-label="Landing navigation">
          <a href="#how-it-works">The bigger picture</a>
          <a href="#farm-preview">Inside RituSarthi</a>
          <Link to={signedIn ? "/farms" : "/login"}>{signedIn ? "Your Farms" : "Sign in"}</Link>
          <Button asChild variant="outline">
            <Link to="/onboarding">
              Set Up Your Farm <ArrowUpRight size={16} />
            </Link>
          </Button>
        </nav>
      </header>

      <main>
        <section className="wl-hero">
          <Reveal className="wl-hero-copy">
            <p className="wl-kicker">
              <span className="wl-kicker-dot" />
              INDIAN WINTER AGRICULTURE
            </p>
            <h1 className="wl-hero-title">
              A season of change.<br />
              A harvest of <em>possibilities.</em>
            </h1>
            <p className="wl-hero-sub">
              Your land. Your season. Your next right move. Make smarter farming decisions through every change winter brings.
            </p>
            <div className="wl-hero-actions">
              <Button className="wl-hero-btn" disabled={busy} onClick={demo}>
                {busy ? "Opening…" : "Explore Demo Farm"}
                <ArrowUpRight size={18} />
              </Button>
              <Button asChild variant="outline" className="wl-hero-btn">
                <Link to="/onboarding">
                  Set Up Your Farm <ArrowRight size={17} />
                </Link>
              </Button>
            </div>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <div className="wl-hero-pillars">
              <span><Leaf size={16} /> Rabi season guidance</span>
              <span><ChartNoAxesCombined size={16} /> Price-aware planning</span>
              <span><MapPin size={16} /> Field-level clarity</span>
            </div>
          </Reveal>

          <Reveal className="wl-hero-media" delay={0.08}>
            <img
              src="/images/winter-mustard-hero.jpg"
              alt="Indian mustard field during a peaceful foggy winter sunrise"
              width="1280"
              height="800"
              fetchPriority="high"
            />
          </Reveal>
        </section>

        <section className="wl-conditions-wrap" aria-label="Winter conditions summary">
          <div className="wl-conditions-head">
            <span>Seasonal morning snapshot · Hooghly region</span>
            <span className="badge badge-amber">
              {isDemoWeather ? "Demo weather values" : "Live Open-Meteo data"}
            </span>
          </div>
          <div className="wl-conditions-grid">
            <article className="wl-cond-card">
              <span className="wl-cond-label"><Snowflake size={15} /> Frost Risk</span>
              <strong className="wl-cond-value">{frostLabel}</strong>
              <span className="wl-cond-sub">{frostPct}% morning frost likelihood</span>
            </article>
            <article className="wl-cond-card">
              <span className="wl-cond-label"><Thermometer size={15} /> Temperature</span>
              <strong className="wl-cond-value">
                {firstDay ? `${firstDay.min_temp_c}°C` : "9.5°C"}
              </strong>
              <span className="wl-cond-sub">Early-morning field minimum</span>
            </article>
            <article className="wl-cond-card">
              <span className="wl-cond-label"><Droplets size={15} /> Dew Conditions</span>
              <strong className="wl-cond-value">{dewLabel}</strong>
              <span className="wl-cond-sub">Plan spraying &amp; picking after mist lifts</span>
            </article>
            <article className="wl-cond-card">
              <span className="wl-cond-label"><Sunrise size={15} /> Daylight</span>
              <strong className="wl-cond-value">~10.7 hrs</strong>
              <span className="wl-cond-sub">Sunrise 6:12 AM · Sunset 4:56 PM (est.)</span>
            </article>
          </div>
        </section>

        <section className="wl-section" aria-labelledby="winter-crops-heading">
          <Reveal className="wl-section-heading">
            <p className="eyebrow">Rabi Season Gallery</p>
            <h2 id="winter-crops-heading">
              A season made for <em>these crops.</em>
            </h2>
            <p>Six key Indian winter crops shaped by cooler nights, morning dew, and tighter harvest windows.</p>
          </Reveal>
          <div className="wl-crop-grid">
            {WINTER_CROPS.map((crop, idx) => (
              <Reveal key={crop.name} delay={idx * 0.04} className="wl-crop-card">
                <div className="wl-crop-img-wrap">
                  <img src={crop.image} alt={`${crop.name} winter crop`} loading="lazy" />
                </div>
                <div className="wl-crop-body">
                  <strong>{crop.name}</strong>
                  <span>{crop.note}</span>
                </div>
              </Reveal>
            ))}
          </div>
        </section>

        <section className="wl-section" aria-labelledby="winter-checklist-heading">
          <Reveal className="wl-checklist-editorial">
            <div className="wl-checklist-copy">
              <span className="wl-checklist-tag">WINTER FIELD NOTES</span>
              <h2 id="winter-checklist-heading">A little care goes a long way this winter.</h2>
              <p>Simple seasonal reminders to help protect crop quality when fog, dew, and cool nights set in.</p>
            </div>
            <ul className="wl-checklist-list">
              {WINTER_CHECKLIST.map(({ icon: Icon, text }, idx) => (
                <li key={text} className="wl-checklist-row">
                  <span className="wl-checklist-num">0{idx + 1}</span>
                  <Icon size={20} strokeWidth={1.5} className="wl-checklist-line-icon" aria-hidden="true" />
                  <span className="wl-checklist-text">{text}</span>
                </li>
              ))}
            </ul>
          </Reveal>
        </section>

        <section id="farm-preview" className="wl-demo-section">
          <Reveal className="wl-demo-copy">
            <p className="eyebrow">FROM THE GROUND UP</p>
            <h2>
              A whole-farm perspective.
              <em>A well-timed harvest.</em>
            </h2>
            <p>
              See what is ready, what is coming and what your farm can handle. One workspace for the decisions that matter.
            </p>
            <button className="text-action" disabled={busy} onClick={demo}>
              Step inside the demo <ArrowUpRight size={17} />
            </button>
          </Reveal>

          <Reveal className="wl-demo-card" delay={0.1}>
            <div className="wl-demo-bar">
              <Brand />
              <span className="demo-caption">DEMONSTRATION DATA</span>
            </div>
            {preview && data ? (
              <>
                <div className="wl-demo-farm-head">
                  <div>
                    <p>
                      <MapPin size={14} />
                      {preview.district}, {preview.state}
                    </p>
                    <h3>{preview.name}</h3>
                  </div>
                  <span className="season-label">WINTER {data.weather.as_of.slice(0, 4)}</span>
                </div>
                <div className="wl-demo-metrics">
                  <div className="wl-demo-metric">
                    <span>Estimated net returns</span>
                    <strong>{money(data.plan.totals.net_paise)}</strong>
                    <small>Illustrative reference plan</small>
                  </div>
                  <div className="wl-demo-metric">
                    <span>Daily workforce</span>
                    <strong>
                      {preview.resources.workers}
                      <small> workers</small>
                    </strong>
                    <small>Configured capacity</small>
                  </div>
                </div>
                <div className="wl-demo-crops">
                  {preview.crops.slice(0, 3).map(c => (
                    <div key={c.id} className="wl-demo-crop-row">
                      <CropPhoto name={c.name} />
                      <div className="wl-demo-crop-info">
                        <strong>{c.name}</strong>
                        <span>
                          {c.quantity_kg.toLocaleString("en-IN")} kg · {dateLabel(c.window_start)}–{dateLabel(c.window_end)}
                        </span>
                      </div>
                      <Leaf size={16} />
                    </div>
                  ))}
                </div>
                <button className="wl-demo-open-btn" onClick={demo} disabled={busy}>
                  Open this farm <ArrowUpRight size={17} />
                </button>
              </>
            ) : (
              <p className="notice">Farm preview is unavailable. You can still set up your own farm.</p>
            )}
          </Reveal>
        </section>

        <section id="how-it-works" className="intelligence-section">
          <Reveal className="section-heading">
            <p className="eyebrow">BETTER TOGETHER</p>
            <h2>
              The field changes.<br />
              <em>Your thinking can, too.</em>
            </h2>
            <p>Three perspectives. One connected harvest decision.</p>
          </Reveal>
          <div className="intelligence-grid">
            {[
              {
                icon: Route,
                number: "01",
                title: "The right crop.\nThe right moment.",
                text: "Coordinate harvest windows with the workers, transport and storage you actually have.",
                foot: "HARVEST OPTIMIZATION",
                tone: "green",
              },
              {
                icon: ChartNoAxesCombined,
                number: "02",
                title: "A little market clarity.\nA better next move.",
                text: "Bring dated prices and market demand into the conversation before the truck leaves.",
                foot: "MARKET INTELLIGENCE",
                tone: "amber",
              },
              {
                icon: Snowflake,
                number: "03",
                title: "When winter shifts,\nshift with it.",
                text: "Review disruptions, rethink the schedule and understand why the next plan changes.",
                foot: "WINTER CRISIS REPLANNING",
                tone: "blue",
              },
            ].map(({ icon: Icon, ...item }, i) => (
              <Reveal key={item.number} delay={i * 0.07} className={"intelligence-feature " + item.tone}>
                <div>
                  <Icon size={27} strokeWidth={1.3} />
                  <span>{item.number}</span>
                </div>
                <h3>
                  {item.title.split("\n").map((line, j) => (
                    <span key={j}>
                      {line}
                      <br />
                    </span>
                  ))}
                </h3>
                <p>{item.text}</p>
                <small>{item.foot}</small>
              </Reveal>
            ))}
          </div>
        </section>

        <section className="wl-section" aria-labelledby="winter-story-heading">
          <Reveal className="wl-story">
            <div className="wl-story-media">
              <img
                src="/images/farmer-story.jpg"
                alt="Indian woman farmer smiling while harvesting in green fields"
                className="wl-story-img"
                loading="lazy"
              />
            </div>
            <div className="wl-story-copy">
              <p className="eyebrow">Every Morning Matters</p>
              <h2 id="winter-story-heading">Every winter morning brings a new decision.</h2>
              <p>
                A sudden drop in temperature, lingering morning fog, or a shift in mandi prices can change when to water,
                pick, and sell. Timely planning helps farmers protect the crop they worked all season to grow.
              </p>
            </div>
          </Reveal>
        </section>

        <Reveal className="wl-closing-cta">
          <Leaf size={36} strokeWidth={1} />
          <h2>Make this winter a season worth harvesting.</h2>
          <Button className="wl-hero-btn" disabled={busy} onClick={demo}>
            Explore Demo Farm <ArrowUpRight size={18} />
          </Button>
        </Reveal>
      </main>

      <footer>
        <Brand />
        <span>RituSarthi · Indian Winter Agriculture</span>
      </footer>
    </div>
  )
}
