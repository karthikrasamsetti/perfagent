import { useEffect, useRef, useState } from 'react'
import { requestJson } from '../api/client'

type Answer = { question: string; answer: string; source: 'rules' | 'ai'; note?: string }

const SUGGESTIONS = ['Did it pass?', 'What was slow?', 'Which requests failed?', 'What changed since the previous run?']

/** Plain questions about the open report, answered from its own numbers. */
export function AskAboutRun({ reportId }: { reportId: () => string | null }) {
  const [id, setId] = useState<string | null>(null)
  const [question, setQuestion] = useState('')
  const [answers, setAnswers] = useState<Answer[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const sync = () => {
      const next = reportId()
      setId(current => {
        if (current !== next) { setAnswers([]); setError(''); setQuestion('') }
        return next
      })
    }
    sync()
    window.addEventListener('perfagent:report-opened', sync)
    return () => window.removeEventListener('perfagent:report-opened', sync)
  }, [reportId])

  if (!id || document.documentElement.dataset.demo === 'true') return null

  async function ask(text: string) {
    const asked = text.trim()
    if (!asked || busy || !id) return
    setBusy(true); setError('')
    try {
      const result = await requestJson<Answer>(`/api/runs/${encodeURIComponent(id)}/ask`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: asked }),
      })
      setAnswers(previous => [result, ...previous].slice(0, 5))
      setQuestion('')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The question could not be answered.')
    } finally {
      setBusy(false)
      input.current?.focus()
    }
  }

  return (
    <section className="ask-run" id="askAboutRun" aria-labelledby="askAboutRunHeading">
      <div className="ask-run-head">
        <h2 id="askAboutRunHeading">Ask about this run</h2>
        <p className="hint">Answers come from this run's own numbers. Nothing is changed or saved.</p>
      </div>
      <form className="ask-run-form" onSubmit={event => { event.preventDefault(); void ask(question) }}>
        <label className="sr-only" htmlFor="askAboutRunInput">Your question</label>
        <input id="askAboutRunInput" ref={input} value={question} maxLength={500} placeholder="For example: why did it fail?"
          onChange={event => setQuestion(event.target.value)} disabled={busy} />
        <button className="btn sm" type="submit" disabled={busy || !question.trim()}>{busy ? 'Answering…' : 'Ask'}</button>
      </form>
      <div className="ask-run-suggestions" role="group" aria-label="Suggested questions">
        {SUGGESTIONS.map(text => (
          <button key={text} type="button" className="btn ghost sm" disabled={busy} onClick={() => void ask(text)}>{text}</button>
        ))}
      </div>
      {error && <p className="ask-run-error" role="alert">{error}</p>}
      <div className="ask-run-answers" aria-live="polite">
        {answers.map((item, index) => (
          <article className="ask-run-answer" key={answers.length - index}>
            <p className="ask-run-question">{item.question}</p>
            <p>{item.answer}</p>
            <p className="ask-run-source">
              {item.source === 'ai' ? "Written by AI from this run's numbers; every figure was checked against the report." : 'From the report.'}
              {item.note ? ' ' + item.note : ''}
            </p>
          </article>
        ))}
      </div>
    </section>
  )
}
