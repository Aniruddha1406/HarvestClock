import { useEffect, useState } from "react"
import { Link, NavLink, Outlet, useLocation } from "react-router-dom"
import { motion, useReducedMotion } from "framer-motion"
import { LayoutDashboard, Sprout, CalendarDays, SlidersHorizontal, Store, Snowflake, Droplets, MessageCircle, Menu, X, ArrowUpRight, Recycle } from "lucide-react"
import { Brand } from "../components/shared"
import { Button } from "../components/ui/button"
import type { DataMode } from "../services/api"

export function Workspace({
  today,
  mode,
  source,
  onModeChange,
  signedIn,
}: {
  signedIn: boolean
  today: string
  mode: DataMode
  source: "demo" | "live"
  onModeChange: (next: DataMode) => void
}) {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const reduced = useReducedMotion()
  useEffect(() => { window.scrollTo({ top: 0, behavior: "instant" }) }, [])
  const links = [["dashboard","Dashboard",LayoutDashboard],["farm","My Farm",Sprout],["calendar","Harvest Calendar",CalendarDays],["simulator","Simulator",SlidersHorizontal],["markets","Markets",Store],["irrigation","Smart Irrigation",Droplets],["crisis","Winter Crisis",Snowflake],["waste","Waste-to-Value",Recycle],["assistant","AI Assistant",MessageCircle]] as const
  return <div className="workspace" onKeyDown={e => { if (e.key === "Escape") setOpen(false) }}><a href="#main-content" className="skip-link">Skip to content</a><aside className={"sidebar " + (open ? "sidebar-open" : "")}><Link to="/" onClick={() => setOpen(false)}><Brand/></Link><div className="sidebar-label">YOUR FARM WORKSPACE</div><nav aria-label="Main navigation">{links.map(([path,label,Icon]) => <NavLink key={path} to={"/app/"+path} onClick={() => setOpen(false)}><Icon size={19}/>{label}{path === "crisis" && <span className="nav-dot"/>}</NavLink>)}</nav><div className="sidebar-bottom"><Snowflake/><h3>Every window matters.</h3><p>A clearer plan for the colder months.</p><Link to={mode === "live" ? "/farms" : "/onboarding"}>{mode === "live" ? "Your farms" : "Set up another farm"} <ArrowUpRight size={14}/></Link>{signedIn && <Link to="/logout">Sign out</Link>}</div><span className="sidebar-foot">HARVESTCLOCK · WINTERHACKS</span></aside>{open && <button className="nav-backdrop" aria-label="Close navigation" onClick={() => setOpen(false)}/>}<div className="workspace-body"><header className="topbar"><Button className="mobile-menu" variant="ghost" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X/> : <Menu/>}</Button><span className="breadcrumb">Workspace <span>/</span> Winter harvest</span><div><Button type="button" variant="outline" onClick={() => onModeChange(mode === "live" ? "demo" : "live")} aria-label="Switch data mode">{mode === "live" ? "Backend Mode" : "Demo Mode"}</Button><span className={"badge " + (source === "live" ? "badge-green" : "badge-amber")}>{source === "live" ? "Live data" : "Demo data"}</span><time>{today} · IST</time><Button asChild variant="outline"><Link to={signedIn ? "/farms" : "/login"}>{signedIn ? "Your farms" : "Sign in"}</Link></Button></div></header><div className="provenance">{mode === "live" ? (source === "demo" ? "Backend workspace · Synthetic weather and prices · " : "Backend workspace · Real farm data · ") + today : "Demo Mode · Synthetic weather, prices and reference plan · " + today}</div><main id="main-content" className="app-main"><motion.div key={location.pathname} initial={reduced ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduced ? 0 : 0.2 }}><Outlet/></motion.div></main><footer className="app-footer"><span>Thoughtfully grown decisions.</span><span>Asia/Kolkata · kg · INR</span></footer></div></div>
}
