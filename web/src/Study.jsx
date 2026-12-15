import { useEffect, useState } from 'react'
import { api } from './lib.js'
import { Menu, Points, Profile } from './Menu.jsx'
import Mock from './Mock.jsx'
import Sage from './Sage.jsx'
import Admin from './Admin.jsx'

const REASONS = {
  awarded: 'Points added.',
  below_pass_mark: 'Score 70% or more to earn points.',
  time_expired: 'Time ran out, so no points this time.',
  too_few_questions: 'This topic needs more questions before it can earn points.',
  retaken_too_soon: 'Wait a few hours before retaking this topic for points.',
  daily_cap_reached: 'You have reached today’s points limit.',
  already_rewarded: 'You already earned points for this topic.',
}

const NAMES = { ENG: 'Use of English', MTH: 'Mathematics', PHY: 'Physics', CHM: 'Chemistry', BIO: 'Biology' }

const newId = () => crypto.randomUUID?.() || '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16))

function Quiz({ quiz, onDone }) {
  const [result, setResult] = useState(quiz)
  const [answers, setAnswers] = useState({})
  const [now, setNow] = useState(Date.now())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const done = result.submitted
  const left = Math.max(0, Math.round((Date.parse(result.expires_at) - now) / 1000))

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])

  const set = (id, value) => setAnswers((all) => ({ ...all, [id]: value }))

  async function submit() {
    setBusy(true)
    setError('')
    const list = Object.entries(answers).map(([id, a]) => ({ question_id: Number(id), ...a }))
    try {
      setResult(await api(`/quizzes/${result.attempt_id}/submit`, 'POST', { answers: list }))
      scrollTo(0, 0)
    } catch (e) { setError(e.message) }
    setBusy(false)
  }

  // Sends once when the clock reaches zero. The button stays available if that fails.
  useEffect(() => { if (left === 0 && !done) submit() }, [left === 0])

  return (
    <main>
      {done ? (
        <section className="score">
          <div className="ring" style={{ '--done': `${(result.score / result.max_score) * 100}%` }}><h1>{result.score}/{result.max_score}</h1></div>
          {result.points && <p>+{result.points.awarded} points. {REASONS[result.points.reason]}</p>}
        </section>
      ) : (
        <div className="clock">
          <span>{Object.keys(answers).length} of {result.questions.length} answered</span>
          <span>{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')} left</span>
          <progress value={Object.keys(answers).length} max={result.questions.length} />
        </div>
      )}

      {result.questions.map((q, n) => {
        const a = answers[q.question_id]
        return (
          <fieldset key={q.question_id} disabled={done || busy}>
            <legend>{n + 1}. {q.body}</legend>
            {q.options.map((o) => {
              const chosen = done ? q.selected_option_id === o.id : a?.option_id === o.id
              const mark = done && o.id === q.correct_option_id ? 'right' : done && chosen ? 'wrong' : chosen ? 'chosen' : ''
              return (
                <label className={`option ${mark}`} key={o.id}>
                  <input type="radio" name={`q${q.question_id}`} checked={chosen} onChange={() => set(q.question_id, { option_id: o.id })} />
                  <b>{o.label}</b>
                  <span>{o.body}{mark === 'right' && ' (correct)'}{mark === 'wrong' && ' (your answer)'}</span>
                </label>
              )
            })}
            {!done && (
              <label className="option">
                <input type="radio" name={`q${q.question_id}`} checked={!!a?.challenge} onChange={() => set(q.question_id, { challenge: { proposed_answer: '', reason: '' } })} />
                None is correct
              </label>
            )}
            {!done && a?.challenge && (
              <>
                <label>Your answer<input value={a.challenge.proposed_answer} onChange={(e) => set(q.question_id, { challenge: { ...a.challenge, proposed_answer: e.target.value } })} /></label>
                <label>Why? (at least 10 characters)<textarea value={a.challenge.reason} onChange={(e) => set(q.question_id, { challenge: { ...a.challenge, reason: e.target.value } })} /></label>
              </>
            )}
            {done && <p>{q.challenged ? 'Sent for review. ' : ''}{q.explanation}</p>}
          </fieldset>
        )
      })}

      <p role="alert">{error}</p>
      {done ? <button onClick={onDone}>Back to topics</button> : <button disabled={busy} onClick={submit}>Submit quiz</button>}
    </main>
  )
}

export default function Study() {
  const [topics, setTopics] = useState(null)
  const [points, setPoints] = useState(0)
  const [quiz, setQuiz] = useState(null)
  const [view, setView] = useState('home')
  const [isAdmin, setAdmin] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (quiz) return
    Promise.all([api('/topics'), api('/me/points'), api('/me')])
      .then(([list, p, me]) => { setTopics(list); setPoints(p.balance); setAdmin(me.role === 'admin') })
      .catch((e) => setError(e.message))
  }, [quiz])

  async function start(topic_id) {
    setError('')
    try { setQuiz(await api('/quizzes', 'POST', { topic_id, client_ref: newId() })) }
    catch (e) { setError(e.message) }
  }

  if (quiz) return <Quiz quiz={quiz} onDone={() => setQuiz(null)} />

  const subjects = [...new Set(topics?.map((t) => t.subject))]

  const menu = <Menu points={points} go={setView} isAdmin={isAdmin} />
  if (view === 'points') return <><Points balance={points} />{menu}</>
  if (view === 'mock') return <Mock menu={menu} />
  if (view === 'admin' && isAdmin) return <><Admin />{menu}</>
  if (view === 'sage') return <><Sage practise={start} startError={error} />{menu}</>
  if (view === 'me') return <><Profile />{menu}</>

  return (
    <>
    <main>
      <section className="hero balance">
        <div><h1>{points}</h1><p>points earned</p></div>
        <img src="/mark-light.png" alt="" width="96" />
      </section>
      <p role="alert">{error}</p>
      {!topics && !error && <p>Loading topics…</p>}
      {topics?.length === 0 && <p>No questions for your subjects yet. Check back soon.</p>}
      {subjects.map((code) => (
        <section key={code}>
          <h2>{NAMES[code] || code}</h2>
          {topics.filter((t) => t.subject === code).map((t) => (
            <button className="topic" key={t.id} onClick={() => start(t.id)}>
              <strong>{t.name}</strong>
              <span>{t.questions} {t.questions === 1 ? 'question' : 'questions'}</span>
            </button>
          ))}
        </section>
      ))}
    </main>
    {menu}
    </>
  )
}
