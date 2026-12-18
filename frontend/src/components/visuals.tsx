import { motion, useReducedMotion } from "framer-motion"
import { Leaf, Map, ArrowUpRight, Snowflake } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router-dom"
import { dateLabel, type Crop } from "../services/api"

const cropPhotos: Record<string, string> = { potato: "potato", strawberry: "strawberry", cauliflower: "cauliflower", "green peas": "peas", carrot: "carrot", tomato: "tomato" }
const CUSTOM_PHOTOS_KEY = "harvestclock.cropPhotos.v1"

function readCustomPhotos(): Record<string, string> {
  if (typeof window === "undefined") return {}
  try {
    const raw = window.localStorage.getItem(CUSTOM_PHOTOS_KEY)
    return raw ? (JSON.parse(raw) as Record<string, string>) : {}
  } catch {
    return {}
  }
}

export function getCustomCropPhoto(cropId?: string, name?: string): string | null {
  const photos = readCustomPhotos()
  if (cropId && photos[cropId]) return photos[cropId]
  const key = name?.trim().toLowerCase()
  return key && photos[`name:${key}`] ? photos[`name:${key}`] : null
}

export function saveCustomCropPhoto(cropId: string, dataUrl: string | null) {
  if (typeof window === "undefined") return
  try {
    const photos = readCustomPhotos()
    if (dataUrl) photos[cropId] = dataUrl
    else delete photos[cropId]
    window.localStorage.setItem(CUSTOM_PHOTOS_KEY, JSON.stringify(photos))
  } catch {
    // ignore storage quota errors
  }
}

export function CropPhoto({ name, cropId, src, className = "" }: { name: string; cropId?: string; src?: string | null; className?: string }) {
  const custom = src ?? getCustomCropPhoto(cropId, name)
  if (custom) return <img className={"crop-photo " + className} src={custom} alt={name} width="160" height="120" loading="lazy"/>
  const image = cropPhotos[name.toLowerCase()]
  return image ? <img className={"crop-photo " + className} src={"/images/" + image + ".webp"} alt={name} width="160" height="120" loading="lazy"/> : <span className={"crop-photo crop-photo-fallback " + className}><Leaf aria-label={name}/></span>
}
export function Reveal({ children, className = "", delay = 0, hover = false }: { children: ReactNode; className?: string; delay?: number; hover?: boolean }) {
  const reduced = useReducedMotion()
  return <motion.div className={className} initial={reduced ? false : { opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} whileHover={hover && !reduced ? { y: -3 } : undefined} viewport={{ once: true, amount: 0.08 }} transition={{ duration: reduced ? 0 : 0.25, delay }}>{children}</motion.div>
}
export function HarvestWindow({ crop, today }: { crop: Crop; today: string }) {
  const start = Date.parse(crop.window_start), end = Date.parse(crop.window_end), current = Date.parse(today)
  const elapsed = current < start ? 0 : current > end ? 100 : end === start ? 100 : Math.round((current - start) / (end - start) * 100)
  const status = today < crop.window_start ? "Maturing" : today > crop.window_end ? "Window passed" : "In harvest window"
  return <div className="harvest-window"><div><span>{dateLabel(crop.window_start)}</span><span>{dateLabel(crop.window_end)}</span></div><div className={"window-track " + (status === "In harvest window" ? "window-ready" : "")} role="progressbar" aria-label={crop.name + " harvest window elapsed"} aria-valuemin={0} aria-valuemax={100} aria-valuenow={elapsed}><span style={{ width: elapsed + "%" }}/></div><p>{status} <span>· harvest window</span></p></div>
}
export function FarmTwinSlot({ farmName, crops, children }: { farmName: string; crops: number; children?: ReactNode }) {
  if (children) return <section className="farm-twin" data-integration-slot="farm-map" aria-label="Farm digital twin">{children}</section>
  return <section className="farm-twin" data-integration-slot="farm-map" aria-label="Farm digital twin integration"><div className="section-top"><div><p className="eyebrow">FIELD INTELLIGENCE</p><h2>Your farm, connected.</h2></div><Map size={20}/></div><div className="twin-body"><div className="twin-emblem"><Leaf size={38} strokeWidth={1}/></div><div><h3>{farmName}</h3><p>{crops} crop lots, one shared view.</p><p className="twin-caption">Interactive plot mapping is being prepared.<br/>Manage your crops while the view takes shape.</p></div></div><div className="twin-bottom"><span><span className="status-dot"/> Digital twin integration ready</span><Link to="/app/farm">View crop collection <ArrowUpRight size={15}/></Link></div></section>
}
export function RiskLabel() { return <span className="risk-label"><Snowflake size={13}/> Crop risk not assessed</span> }
