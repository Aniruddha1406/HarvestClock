import type { ReactNode } from "react"
import { Sprout } from "lucide-react"
export function Brand() {
  return (
    <span className="brand">
      <span className="brand-icon hc-brand-mark" aria-hidden="true">
        <svg viewBox="0 0 32 32" width="22" height="22" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M5 23.5c3.5-2.1 7.2-3.1 11-3.1s7.5 1 11 3.1" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M9.5 19.6a6.5 6.5 0 0 1 13 0" fill="#D9A928" fillOpacity="0.92" />
          <path d="M16 19.6V9.2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M16 14.5c-2.8-.2-4.8-1.9-5-4.7 2.8.2 4.8 1.9 5 4.7Z" fill="currentColor" />
          <path d="M16 16.5c2.6-.2 4.6-1.8 4.8-4.4-2.6.2-4.6 1.8-4.8 4.4Z" fill="currentColor" fillOpacity="0.88" />
        </svg>
      </span>
      HarvestClock<span className="brand-dot">.</span>
    </span>
  )
}
export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return <section className={"card " + className}>{title && <h2>{title}</h2>}{children}</section>
}
export function Field({ label, children }: { label: string; children: ReactNode }) { return <label className="field"><span>{label}</span>{children}</label> }
export function Empty({ title, children }: { title: string; children?: ReactNode }) { return <div className="empty"><Sprout size={32}/><h3>{title}</h3>{children}</div> }
export function IntegrationSlot({ kind, children }: { kind: "farm-map" | "harvest-calendar"; children?: ReactNode }) {
  return <section data-integration-slot={kind} className="integration-slot">{children ?? <Empty title={kind === "farm-map" ? "Your farm, at a glance" : "A clearer view of your harvest"}><p>{kind === "farm-map" ? "Interactive plot view will connect here." : "The interactive calendar will connect here."}</p><span className="badge">Visualization coming soon</span></Empty>}</section>
}
