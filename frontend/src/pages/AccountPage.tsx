import { useEffect, useState, type FormEvent } from "react"
import { Link, Navigate, useNavigate } from "react-router-dom"
import { ArrowRight, ArrowUpRight, MapPin, Plus } from "lucide-react"
import { Brand, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { auth, liveApi, type Account, type Farm } from "../services/api"
import "./account.css"

export function AccountPage({ action, account }: { action: "login" | "register" | "logout"; account: Account | null }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const navigate = useNavigate()
  const signingOut = action === "logout"
  const registering = action === "register"
  const title = signingOut ? "Sign out" : registering ? "Create your account" : "Sign in"
  const subtitle = signingOut
    ? "You can sign back in anytime to access your saved farms."
    : registering
      ? "Set up your private RituSarthi workspace for the winter season."
      : "Welcome back. Enter your details to open your farm workspace."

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

  return (
    <div className="rs-auth-shell">
      <aside className="rs-auth-visual" aria-hidden="true">
        <img
          src="/images/winter-mustard-hero.jpg"
          alt=""
          className="rs-auth-visual-img"
        />
        <div className="rs-auth-visual-content">
          <p className="eyebrow">INDIAN WINTER AGRICULTURE</p>
          <h2>Plan every harvest window with quiet confidence.</h2>
          <p>
            Coordinate crops, labour, cold storage, and mandi prices in one calm workspace built for Rabi season decisions.
          </p>
        </div>
      </aside>

      <main className="rs-auth-panel">
        <div className="rs-auth-card">
          <Link to="/" className="rs-auth-brand" aria-label="RituSarthi home">
            <Brand />
          </Link>

          <div className="rs-auth-header">
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>

          <form className="form-stack" onSubmit={submit}>
            {signingOut ? (
              <p className="muted">Sign out of <strong>{account?.email}</strong> on this browser?</p>
            ) : (
              <>
                <Field label="Email">
                  <input name="email" type="email" autoComplete="email" placeholder="farmer@example.com" required />
                </Field>
                <Field label="Password">
                  <input
                    name="password"
                    type="password"
                    autoComplete={registering ? "new-password" : "current-password"}
                    minLength={registering ? 12 : 1}
                    maxLength={128}
                    required
                  />
                </Field>
                {registering && <p className="small muted">Use at least 12 characters.</p>}
              </>
            )}

            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}

            <Button className="rs-auth-submit" disabled={busy}>
              {busy ? "Please wait…" : title}
            </Button>
          </form>

          <div className="rs-auth-footer">
            {signingOut ? (
              <Link to="/farms" className="rs-auth-link">
                Cancel and return to farms
              </Link>
            ) : registering ? (
              <>
                <span>Already have an account?</span>
                <Link to="/login" className="rs-auth-link">
                  Sign in
                </Link>
              </>
            ) : (
              <>
                <span>New to RituSarthi?</span>
                <Link to="/signup" className="rs-auth-link">
                  Create an account
                </Link>
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  )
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

  return (
    <div className="rs-farms-shell">
      <header className="rs-farms-topbar">
        <Link to="/" aria-label="RituSarthi home">
          <Brand />
        </Link>
        <div className="rs-farms-topbar-actions">
          <Button asChild>
            <Link to="/onboarding?mode=live">
              <Plus size={16} /> Set up a farm
            </Link>
          </Button>
          <Link to="/logout" className="rs-signout-link">
            Sign out
          </Link>
        </div>
      </header>

      <main className="rs-farms-container">
        <div className="rs-farms-heading">
          <p className="eyebrow">YOUR PRIVATE WORKSPACE</p>
          <h1>Your Farms</h1>
          <p>Select a farm to open its winter harvest schedule, or set up a new farm for the season.</p>
        </div>

        {error ? (
          <div className="rs-auth-card">
            <p role="alert" className="error">{error}</p>
            <Button
              variant="outline"
              onClick={() => {
                setError("")
                setAttempt(value => value + 1)
              }}
            >
              Retry
            </Button>
          </div>
        ) : farms === null ? (
          <div className="loading" role="status">
            <span className="spinner" /> Loading your farms…
          </div>
        ) : farms.length ? (
          <div className="rs-farms-grid">
            {farms.map(farm => (
              <button
                key={farm.id}
                type="button"
                className="rs-farm-card"
                onClick={() => onSelect(farm)}
              >
                <div className="rs-farm-card-top">
                  <h2>{farm.name}</h2>
                  <p>
                    <MapPin size={14} /> {farm.district}, {farm.state}
                  </p>
                </div>
                <div className="rs-farm-card-foot">
                  <span>{farm.crops.length} crop {farm.crops.length === 1 ? "lot" : "lots"}</span>
                  <span>
                    Open workspace <ArrowUpRight size={15} />
                  </span>
                </div>
              </button>
            ))}
          </div>
        ) : (
          <section className="rs-farms-empty">
            <div className="rs-farms-empty-media">
              <img
                src="/images/winter-farmer-morning.jpg"
                alt="Indian farmer walking through a winter field at sunrise"
              />
            </div>
            <div className="rs-farms-empty-copy">
              <p className="eyebrow">GETTING STARTED</p>
              <h2>Plant your first season.</h2>
              <p>
                You haven&apos;t added a farm yet. Set up your land, crops, and daily resources to start planning your winter harvest.
              </p>
              <Button asChild>
                <Link to="/onboarding?mode=live">
                  Set up a farm <ArrowRight size={16} />
                </Link>
              </Button>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
