import { useEffect, useState } from 'react'
import { api } from './lib.js'

// Answers are kept on the phone so a refresh or dropped network does not lose them.
const read = (id) => { try { return JSON.parse(localStorage.getItem(`mock${id}`)) || {} } catch { return {} } }
const keep = (id, v) => { try { localStorage.setItem(`mock${id}`, JSON.stringify(v)) } catch {} }

function Exam({ exam, onResult }) {
  const [answers, setAnswers] = useState(() => read(exam.attempt_id))
  const [at, setAt] = useState(0)
  const [now, setNow] = useState(Date.now())
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const q = exam.questions[at]
  const left = Math.max(0, Math.round((Date.parse(exam.expires_at) - now) / 1000))
  const answered = Object.keys(answers).length
  const subjects = [...new Set(exam.questions.map((x) => x.subject))]

  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])

  async function submit() {
    setBusy(true); setError('')
    const list = Object.entries(answers).map(([id, option_id]) => ({ question_id: Number(id), option_id }))
    try { onResult(await api(`/mocks/${exam.attempt_id}/submit`, 'POST', { answers: list })); scrollTo(0, 0) }
    catch (e) { setError(e.message); setBusy(false) }
  }
  useEffect(() => { if (left === 0) submit() }, [left === 0])

  const choose = (id) => { const next = { ...answers, [q.question_id]: id }; setAnswers(next); keep(exam.attempt_id, next) }

  return (
    <main>
      <div className="clock">
        <span>{answered} of {exam.questions.length} answered</span>
        <span>{Math.floor(left / 3600) > 0 && `${Math.floor(left / 3600)}:`}{String(Math.floor(left / 60) % 60).padStart(2, '0')}:{String(left % 60).padStart(2, '0')}</span>
      </div>
      <div className="tabs">
        {subjects.map((s) => <button key={s} className={s === q.subject ? 'on' : ''} onClick={() => setAt(exam.questions.findIndex((x) => x.subject === s))}>{s}</button>)}
      </div>
      <fieldset disabled={busy}>
        <legend>{at + 1}. {q.body}</legend>
        {q.options.map((o) => (
          <label className={`option ${answers[q.question_id] === o.id ? 'chosen' : ''}`} key={o.id}>
            <input type="radio" name={`q${q.question_id}`} checked={answers[q.question_id] === o.id} onChange={() => choose(o.id)} />
            <b>{o.label}</b><span>{o.body}</span>
          </label>
        ))}
      </fieldset>
      <div className="pair">
        <button disabled={at === 0} onClick={() => setAt(at - 1)}>Previous</button>
        <button disabled={at === exam.questions.length - 1} onClick={() => setAt(at + 1)}>Next</button>
      </div>
      <div className="map" aria-label="Question map">
        {exam.questions.map((x, n) => <button key={x.question_id} className={`${answers[x.question_id] ? 'done' : ''} ${n === at ? 'on' : ''}`} onClick={() => setAt(n)}>{n + 1}</button>)}
      </div>
      <p role="alert">{error}</p>
      {asking && <p>{exam.questions.length - answered} unanswered. You cannot return after submitting.</p>}
      <button disabled={busy} onClick={() => (asking ? submit() : setAsking(true))}>{asking ? 'Yes, submit my exam' : 'Submit exam'}</button>
      {asking && <button className="link" onClick={() => setAsking(false)}>Keep working</button>}
    </main>
  )
}

export default function Mock({ menu, onBusy }) {
  const [exam, setExam] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function start(size) {
    setError(''); setBusy(true)
    const client_ref = crypto.randomUUID?.() || '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16))
    try { setExam(await api('/mocks', 'POST', { size, client_ref })) } catch (e) { setError(e.message) }
    setBusy(false)
  }

  if (exam && !exam.submitted) return <Exam exam={exam} onResult={setExam} />

  if (exam) return (
    <>
      <main>
        <section className="hero score">
          <h1>{exam.subjects.reduce((sum, s) => sum + s.marks, 0)} / {exam.subjects.length * 100}</h1>
          <p>{exam.score} of {exam.max_score} correct</p>
          {exam.late && <p>Submitted after time, so answers were not counted.</p>}
        </section>
        {exam.subjects.map((s) => <label key={s.name}>{s.name}: {s.marks}<progress value={s.marks} max="100" /></label>)}
        <h2>Review</h2>
        {exam.questions.map((q, n) => {
          const text = (id) => q.options.find((o) => o.id === id)
          const yours = text(q.selected_option_id)
          const right = text(q.correct_option_id)
          return (
            <details key={q.question_id}>
              <summary>{n + 1}. {q.is_correct ? 'Correct' : yours ? 'Wrong' : 'Not answered'}</summary>
              <p>{q.body}</p>
              <p>Answer: {right?.label}. {right?.body}</p>
              {yours && !q.is_correct && <p>You chose: {yours.label}. {yours.body}</p>}
              <p>{q.explanation}</p>
            </details>
          )
        })}
      </main>
      {menu}
    </>
  )

  return (
    <>
      <main>
        <h1>Mock exam</h1>
        <p>The clock keeps running once you start, even if you leave.</p>
        <button className="topic" disabled={busy} onClick={() => start('short')}><strong>Short mock</strong><span>12 minutes</span></button>
        <button className="topic" disabled={busy} onClick={() => start('full')}><strong>Full mock</strong><span>2 hours</span></button>
        <p role="alert">{error}</p>
      </main>
      {menu}
    </>
  )
}
