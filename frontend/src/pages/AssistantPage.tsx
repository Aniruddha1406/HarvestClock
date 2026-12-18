import { useState, type FormEvent } from "react"
import { MessageCircle, Send, Sparkles } from "lucide-react"
import { Card, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { Reveal } from "../components/visuals"
import { liveApi, type AIExplanation, type Farm } from "../services/api"

type ChatTurn = {
  id: string
  question: string
  language: string
  answer: AIExplanation
}

const SUGGESTED_QUESTIONS = [
  "What should I do for the upcoming weather?",
  "How should I compost my crop residue?",
  "Is it safe to spray pesticides right now, and what should I avoid?",
  "Which crop should I harvest first?",
]

export function AssistantPage({ farm }: { farm: Farm }) {
  const [question, setQuestion] = useState("")
  const [language, setLanguage] = useState("en")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [history, setHistory] = useState<ChatTurn[]>([])

  async function ask(text: string) {
    const trimmed = text.trim()
    if (!trimmed || busy) return
    setBusy(true)
    setError("")
    try {
      const answer = await liveApi.chat({
        farm_id: farm.id,
        message: trimmed,
        language,
      })
      setHistory(prev => [{ id: crypto.randomUUID(), question: trimmed, language, answer }, ...prev])
      setQuestion("")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not reach the farm assistant.")
    } finally {
      setBusy(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void ask(question)
  }

  return (
    <div className="page-stack">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">FARM-GROUNDED GUIDANCE</p>
          <h1>AI Assistant</h1>
          <p className="muted">
            Ask about upcoming weather prep, composting your crop residue, safe spraying, or harvest priority for{" "}
            <strong>{farm.name}</strong> ({farm.district}, {farm.state}).
          </p>
        </div>
      </Reveal>

      <Card title="Ask your farm advisor">
        <form className="form-stack" onSubmit={handleSubmit}>
          <div className="form-grid">
            <Field label="Your question">
              <input
                value={question}
                onChange={e => setQuestion(e.target.value)}
                placeholder="e.g. Can I compost my tomato vines or spray before rain?"
                maxLength={2000}
                required
              />
            </Field>
            <Field label="Language">
              <select value={language} onChange={e => setLanguage(e.target.value)}>
                <option value="en">English</option>
                <option value="hi">हिन्दी (Hindi)</option>
                <option value="bn">বাংলা (Bengali)</option>
              </select>
            </Field>
          </div>
          <div className="actions">
            <Button type="submit" disabled={busy || !question.trim()}>
              <Send size={15} /> {busy ? "Thinking…" : "Ask assistant"}
            </Button>
          </div>
        </form>

        <div className="actions mt">
          {SUGGESTED_QUESTIONS.map(prompt => (
            <Button
              key={prompt}
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => void ask(prompt)}
            >
              <Sparkles size={14} /> {prompt}
            </Button>
          ))}
        </div>

        {error && <p role="alert" className="error mt">{error}</p>}
      </Card>

      {history.map(turn => (
        <Card key={turn.id} title={turn.question}>
          <p className="muted">
            <MessageCircle size={14} /> Source:{" "}
            <strong>{turn.answer.generator === "bedrock" ? "Bedrock Mantle" : "Verified Agronomy Rules"}</strong>
          </p>
          <p>{turn.answer.summary}</p>
          <ul>
            {turn.answer.reasons.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
          <p className="small muted">{turn.answer.assumptions.join(" · ")}</p>
        </Card>
      ))}
    </div>
  )
}
