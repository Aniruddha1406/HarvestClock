import { useEffect, useState, type FormEvent } from "react"
import { Link, Navigate, useNavigate } from "react-router-dom"
import { Brand, Card, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { auth, liveApi, type Account, type Farm } from "../services/api"

export function AccountPage({ action, account }: { action: "login" | "register" | "logout"; account: Account | null }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const navigate = useNavigate()
  const signingOut = action === "logout"
  const registering = action === "register"
  const title = signingOut ? "Sign out" : registering ? "Create your account" : "Sign in"

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError("")
    try {
      if (signingOut) await auth.signOut()
      else await auth.signIn(action, { email: String(form.get("email")), password: String(form.get("password")) })
      navigate(signingOut ? "/" : "/farms", { replace: true })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Account request failed.")
    } finally {
      setBusy(false)
    }
  }

  if (signingOut && !account) return <Navigate to="/" replace />
  if (!signingOut && account) return <Navigate to="/farms" replace />
  return <main className="page-stack account-shell">
    <Link to="/"><Brand /></Link>
    <Card title={title}>
      <form className="form-stack" onSubmit={submit}>
        {signingOut ? <p>Sign out of {account?.email} on this browser?</p> : <>
          <Field label="Email"><input name="email" type="email" autoComplete="email" required /></Field>
          <Field label="Password"><input name="password" type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            minLength={registering ? 12 : 1} maxLength={128} required /></Field>
          {registering && <p className="muted">Use at least 12 characters.</p>}
        </>}
        {error && <p role="alert" className="error">{error}</p>}
        <div className="actions"><Button disabled={busy}>{busy ? "Please wait…" : title}</Button>
          {signingOut ? <Link to="/farms">Cancel</Link> : registering
            ? <Link to="/login">Already registered? Sign in</Link>
            : <Link to="/signup">Create an account</Link>}
        </div>
      </form>
    </Card>
  </main>
}

export function FarmChooser({ onSelect }: { onSelect: (farm: Farm) => void }) {
  const [farms, setFarms] = useState<Farm[] | null>(null)
  const [error, setError] = useState("")
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    void liveApi.listFarms().then(items => {
      if (active) setFarms(items)
    }).catch(cause => {
      if (active) setError(cause instanceof Error ? cause.message : "Could not load your farms.")
    })
    return () => { active = false }
  }, [attempt])
  return <main className="page-stack account-shell">
    <Link to="/"><Brand /></Link>
    <Card title="Your farms">
      <div className="form-stack">
        {error ? <><p role="alert">{error}</p><Button variant="outline" onClick={() => {
          setError("")
          setAttempt(value => value + 1)
        }}>Retry</Button></> : farms === null ? <p role="status">Loading your farms…</p> : farms.length
          ? farms.map(farm => <Button key={farm.id} variant="outline" onClick={() => onSelect(farm)}>
            {farm.name} · {farm.district}
          </Button>)
          : <p>Create a farm to start your private workspace.</p>}
        <div className="actions">
          <Button asChild><Link to="/onboarding?mode=live">Set up a farm</Link></Button>
          <Link to="/logout">Sign out</Link>
        </div>
      </div>
    </Card>
  </main>
}
