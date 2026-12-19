import type { ReactNode } from "react"
import { Sprout } from "lucide-react"
export function Brand() {
  return (
    <span className="brand">
      <img
        src="/images/ritusathi-logo.jpg"
        alt="RituSarthi logo"
        className="brand-logo"
        width={56}
        height={56}
      />
      RituSarthi<span className="brand-dot">.</span>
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
