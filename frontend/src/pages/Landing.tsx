import { Link } from "react-router-dom"
import { ArrowUpRight, ArrowRight, ChartNoAxesCombined, Snowflake, Route, Leaf, MapPin } from "lucide-react"
import { Brand } from "../components/shared"
import { Button } from "../components/ui/button"
import { CropPhoto, Reveal } from "../components/visuals"
import { dateLabel, money, type Farm } from "../services/api"
import type { Intelligence } from "../services/weatherPlaces"

export function Landing({ demo, busy, error, preview, data, signedIn }: {
  demo: () => void
  busy: boolean
  error: string
  preview: Farm | null
  data: Intelligence | null
  signedIn: boolean
}) {
  return <div className="landing">
    <header className="public-header">
      <Link to="/" aria-label="HarvestClock home"><Brand /></Link>
      <nav aria-label="Landing navigation">
        <a href="#how-it-works">The bigger picture</a>
        <a href="#farm-preview">Inside HarvestClock</a>
        <div className="landing-account-actions">
          <Button asChild variant="outline">
            <Link to={signedIn ? "/logout" : "/login"}>{signedIn ? "Sign out" : "Sign in"}</Link>
          </Button>
          <Button asChild>
            <Link to={signedIn ? "/farms" : "/signup"}>{signedIn ? "Your farms" : "Sign up"}</Link>
          </Button>
        </div>
      </nav>
    </header>
    <main>
      <section className="reference-hero">
        <Reveal className="reference-copy"><p className="hero-kicker"><span/> AGRICULTURAL INTELLIGENCE, IN SEASON</p><h1>Every crop has<br/>a window.<br/>Every harvest<br/>has a <em>price.</em></h1><p className="hero-promise"><strong>Your land. Your labour. Your next right move.</strong><br/>Bring every harvest decision into focus,<br/>even when winter changes the plan.</p><div className="actions"><Button disabled={busy} onClick={demo}>{busy ? "Opening?" : "Explore Demo Farm"}<ArrowUpRight size={18}/></Button><Button asChild variant="outline"><Link to="/onboarding">Set Up Your Farm <ArrowRight size={17}/></Link></Button></div>{error && <p role="alert" className="error">{error}</p>}<div className="hero-features"><span><Leaf size={17}/> In-season guidance</span><span><ChartNoAxesCombined size={17}/> Price-aware planning</span><span><MapPin size={17}/> Field-level clarity</span></div></Reveal>
        <Reveal className="reference-photo" delay={0.08}><img src="/images/indian-farmland.webp" alt="Illustrative aerial view of patchwork Indian farmland" width="1536" height="1024" fetchPriority="high"/><Leaf className="hero-leaf" size={38} strokeWidth={1}/><div className="photo-context"><small>WINTER SEASON</small><strong>West Bengal · Winter crops</strong><span>Illustrative generated imagery</span></div></Reveal>
      </section>
      <div className="principle-strip"><span><Leaf size={18}/> Rooted in Indian agriculture</span><span>Every crop, considered.</span><span>Every resource, connected.</span><span>Every decision, explained.</span></div>
      <section id="farm-preview" className="preview-section">
        <Reveal className="preview-intro"><p className="eyebrow">FROM THE GROUND UP</p><h2>A whole-farm perspective.<br/><em>A well-timed harvest.</em></h2><p>See what is ready, what is coming and what your farm can handle. One workspace for the decisions that matter.</p><button className="text-action" disabled={busy} onClick={demo}>Step inside the demo <ArrowUpRight size={17}/></button></Reveal>
        <Reveal className="application-preview" delay={0.1}><div className="preview-bar"><Brand/><span className="demo-caption">DEMONSTRATION DATA</span></div>{preview && data ? <><div className="preview-farm"><div><p><MapPin size={13}/>{preview.district}, {preview.state}</p><h3>{preview.name}</h3></div><span className="season-label">WINTER {data.weather.as_of.slice(0,4)}</span></div><div className="preview-metrics"><div><span>Estimated net returns</span><strong>{money(data.plan.totals.net_paise)}</strong><small>Illustrative reference plan</small></div><div><span>Daily workforce</span><strong>{preview.resources.workers}<small> workers</small></strong><small>Configured capacity</small></div></div><div className="preview-crops">{preview.crops.slice(0,3).map(c => <div key={c.id}><CropPhoto name={c.name}/><div><strong>{c.name}</strong><span>{c.quantity_kg.toLocaleString("en-IN")} kg Â· {dateLabel(c.window_start)}â€“{dateLabel(c.window_end)}</span></div><Leaf size={15}/></div>)}</div><button className="preview-open" onClick={demo} disabled={busy}>Open this farm <ArrowUpRight size={16}/></button></> : <p className="notice">Farm preview is unavailable. You can still set up your own farm.</p>}</Reveal>
      </section>
      <section id="how-it-works" className="intelligence-section"><Reveal className="section-heading"><p className="eyebrow">BETTER TOGETHER</p><h2>The field changes.<br/><em>Your thinking can, too.</em></h2><p>Three perspectives. One connected harvest decision.</p></Reveal><div className="intelligence-grid">{[
        { icon: Route, number: "01", title: "The right crop.\nThe right moment.", text: "Coordinate harvest windows with the workers, transport and storage you actually have.", foot: "HARVEST OPTIMIZATION", tone: "green" },
        { icon: ChartNoAxesCombined, number: "02", title: "A little market clarity.\nA better next move.", text: "Bring dated prices and market demand into the conversation before the truck leaves.", foot: "MARKET INTELLIGENCE", tone: "amber" },
        { icon: Snowflake, number: "03", title: "When winter shifts,\nshift with it.", text: "Review disruptions, rethink the schedule and understand why the next plan changes.", foot: "WINTER CRISIS REPLANNING", tone: "blue" },
      ].map(({ icon: Icon, ...item },i) => <Reveal key={item.number} delay={i*0.07} className={"intelligence-feature "+item.tone}><div><Icon size={27} strokeWidth={1.3}/><span>{item.number}</span></div><h3>{item.title.split("\n").map((line,j) => <span key={j}>{line}<br/></span>)}</h3><p>{item.text}</p><small>{item.foot}</small></Reveal>)}</div></section>
      <Reveal className="closing-cta"><Leaf size={36} strokeWidth={1}/><h2>Good timing starts<br/>with a clearer picture.</h2><Button disabled={busy} onClick={demo}>Explore Demo Farm <ArrowUpRight size={18}/></Button><p>Six crops. One West Bengal farm. A season of possibilities.</p></Reveal>
    </main>
    <footer><Brand/><span>Built for Winter, Runs on AWS.</span><a href="https://www.pexels.com/photo/rural-landscape-in-winter-10479603/" target="_blank" rel="noreferrer">Photography by Michael Pointner / Pexels â†—</a></footer>
  </div>
}


