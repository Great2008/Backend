import { useEffect, useState } from 'react'
import { api, download, upload } from './lib.js'

const STATUSES = ['draft', 'published', 'retired']
const PAGE = 20

function Options({ options, correct }) {
  return Object.entries(options).map(([label, body]) => (
    <p key={label} className={`option ${label === correct ? 'right' : ''}`}>
      <b>{label}</b>
      <span>{body}{label === correct && ' (correct)'}</span>
    </p>
  ))
}

function Editor({ q, onDone }) {
  const [form, setForm] = useState({ body: q.body, explanation: q.explanation || '', source: q.source || '', usage_rights: q.usage_rights || '', correct: q.correct, options: { ...q.options } })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }))

  async function save() {
    setBusy(true)
    setError('')
    const payload = { body: form.body.trim(), correct: form.correct, options: Object.fromEntries(Object.entries(form.options).map(([k, v]) => [k, v.trim()])) }
    for (const key of ['explanation', 'source', 'usage_rights']) if (form[key].trim()) payload[key] = form[key].trim()
    try {
      await api(`/admin/questions/${q.id}`, 'PATCH', payload)
      onDone(true)
    } catch (e) { setError(e.message); setBusy(false) }
  }

  return (
    <>
      <p className="meta">Editing #{q.id}</p>
      <label>Question<textarea rows={5} value={form.body} onChange={(e) => set('body', e.target.value)} /></label>
      {'ABCD'.split('').map((label) => (
        <label key={label}>Option {label}<input value={form.options[label] || ''} onChange={(e) => set('options', { ...form.options, [label]: e.target.value })} /></label>
      ))}
      <label>Correct option
        <select value={form.correct} onChange={(e) => set('correct', e.target.value)}>
          {'ABCD'.split('').map((label) => <option key={label}>{label}</option>)}
        </select>
      </label>
      <label>Explanation<textarea rows={3} value={form.explanation} onChange={(e) => set('explanation', e.target.value)} /></label>
      <label>Source<input value={form.source} onChange={(e) => set('source', e.target.value)} /></label>
      <label>Usage rights<input value={form.usage_rights} onChange={(e) => set('usage_rights', e.target.value)} /></label>
      <p role="alert">{error}</p>
      <div className="pair">
        <button disabled={busy} onClick={save}>Save</button>
        <button className="ghost" disabled={busy} onClick={() => onDone(false)}>Cancel</button>
      </div>
    </>
  )
}

function QuestionCard({ q, picked, onPick, onChanged }) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function retire() {
    if (!confirm('Retire this question? Students will no longer see it.')) return
    setBusy(true)
    setError('')
    try { await api(`/admin/questions/${q.id}/retire`, 'POST'); onChanged() }
    catch (e) { setError(e.message); setBusy(false) }
  }

  if (editing) return <article className="q"><Editor q={q} onDone={(saved) => { setEditing(false); if (saved) onChanged() }} /></article>

  const missing = [!q.explanation && 'explanation', !q.source && 'source', !q.usage_rights && 'usage rights'].filter(Boolean)
  return (
    <article className="q">
      <p className="meta">#{q.id} · {q.subject} · {q.topic}</p>
      <p className="pl">{q.body}</p>
      <Options options={q.options} correct={q.correct} />
      <p>{q.explanation}</p>
      <p className="meta">Source: {q.source || '—'} · Rights: {q.usage_rights || '—'}</p>
      {q.status === 'draft' && missing.length > 0 && <p className="meta">Needs before publishing: {missing.join(', ')}</p>}
      {q.status === 'draft' && (
        <>
          <label className="option">
            <input type="checkbox" checked={picked} onChange={() => onPick(q.id)} />
            Select to publish
          </label>
          <button className="ghost" onClick={() => setEditing(true)}>Edit</button>
        </>
      )}
      {q.status === 'published' && <button className="dark" disabled={busy} onClick={retire}>Retire</button>}
      <p role="alert">{error}</p>
    </article>
  )
}

function Questions() {
  const [status, setStatus] = useState('draft')
  const [list, setList] = useState(null)
  const [more, setMore] = useState(false)
  const [picked, setPicked] = useState([])
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  async function load(reset = true) {
    setError('')
    try {
      const rows = await api(`/admin/questions?status=${status}&limit=${PAGE}&offset=${reset ? 0 : list.length}`)
      setList(reset ? rows : [...list, ...rows])
      setMore(rows.length === PAGE)
    } catch (e) { setError(e.message) }
  }
  useEffect(() => { setList(null); setPicked([]); setNote(''); load() }, [status])

  const toggle = (id) => setPicked((all) => (all.includes(id) ? all.filter((x) => x !== id) : [...all, id]))

  async function publish() {
    setBusy(true)
    setError('')
    try {
      const r = await api('/admin/questions/publish', 'POST', { ids: picked })
      setNote(`Published ${r.published.length}.${r.not_published.length ? ` Not published: ${r.not_published.join(', ')}. Each needs an explanation, source and usage rights.` : ''}`)
      setPicked([])
      await load()
    } catch (e) { setError(e.message) }
    setBusy(false)
  }

  async function send(event) {
    const file = event.target.files[0]
    event.target.value = ''
    if (!file) return
    setBusy(true)
    setError('')
    setNote('')
    try {
      const r = await upload('/admin/questions/upload', file)
      setNote(`Added ${r.added_as_draft} as drafts. Skipped ${r.skipped_duplicates} duplicates.`)
      if (status === 'draft') await load(); else setStatus('draft')
    } catch (e) { setError(e.message) }
    setBusy(false)
  }

  async function template() {
    try { await download('/admin/questions/template', 'reads_questions.xlsx') }
    catch (e) { setError(e.message) }
  }

  return (
    <>
      <h2>Upload questions</h2>
      <button className="ghost" onClick={template}>Download the template</button>
      <label>Choose a filled .xlsx<input type="file" accept=".xlsx" disabled={busy} onChange={send} /></label>
      <p>{note}</p>
      <p role="alert" className="pl">{error}</p>

      <h2>Question bank</h2>
      <div className="tabs">
        {STATUSES.map((s) => <button key={s} className={s === status ? 'on' : ''} onClick={() => setStatus(s)}>{s}</button>)}
      </div>
      {status === 'draft' && list?.length > 0 && (
        <div className="pair">
          <button disabled={busy || picked.length === 0} onClick={publish}>Publish {picked.length || ''}</button>
          <button className="ghost" onClick={() => setPicked(picked.length ? [] : list.slice(0, 200).map((q) => q.id))}>{picked.length ? 'Clear' : 'Select all'}</button>
        </div>
      )}
      {!list && !error && <p>Loading…</p>}
      {list?.length === 0 && <p>No {status} questions.</p>}
      {list?.map((q) => <QuestionCard key={q.id} q={q} picked={picked.includes(q.id)} onPick={toggle} onChanged={() => load()} />)}
      {more && <button className="ghost" onClick={() => load(false)}>Load more</button>}
    </>
  )
}

function Challenges() {
  const [status, setStatus] = useState('pending')
  const [list, setList] = useState(null)
  const [notes, setNotes] = useState({})
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  async function load() {
    setError('')
    try { setList(await api(`/admin/challenges?status=${status}&limit=50`)) }
    catch (e) { setError(e.message) }
  }
  useEffect(() => { setList(null); setNote(''); load() }, [status])

  async function decide(c, verdict) {
    if (verdict === 'accept' && !confirm('Accept? The student gets the mark and this question is retired.')) return
    setBusy(true)
    setError('')
    try {
      const r = await api(`/admin/challenges/${c.id}/${verdict}`, 'POST', { note: notes[c.id]?.trim() || null })
      setNote(verdict === 'accept' ? `Accepted. ${r.question_retired ? 'The question is retired. ' : ''}Points are not recalculated.` : 'Rejected.')
      setList((all) => all.filter((x) => x.id !== c.id))
    } catch (e) { setError(e.message) }
    setBusy(false)
  }

  return (
    <>
      <h2>Student challenges</h2>
      <div className="tabs">
        {['pending', 'accepted', 'rejected'].map((s) => <button key={s} className={s === status ? 'on' : ''} onClick={() => setStatus(s)}>{s}</button>)}
      </div>
      <p>{note}</p>
      <p role="alert">{error}</p>
      {!list && !error && <p>Loading…</p>}
      {list?.length === 0 && <p>No {status} challenges.</p>}
      {list?.map((c) => (
        <article className="q" key={c.id}>
          <p className="meta">Question #{c.question_id} · {c.subject} · {c.topic}{c.question_status !== 'published' && ` · ${c.question_status}`}</p>
          <p className="pl">{c.body}</p>
          <Options options={c.options} correct={c.correct} />
          <p>{c.explanation}</p>
          <h2>The student says</h2>
          <p className="pl"><b>Answer:</b> {c.proposed_answer}</p>
          <p className="pl"><b>Reason:</b> {c.reason}</p>
          {status === 'pending' ? (
            <>
              <label>Note (optional)<input maxLength={500} value={notes[c.id] || ''} onChange={(e) => setNotes({ ...notes, [c.id]: e.target.value })} /></label>
              <div className="pair">
                <button disabled={busy} onClick={() => decide(c, 'accept')}>Accept</button>
                <button className="dark" disabled={busy} onClick={() => decide(c, 'reject')}>Reject</button>
              </div>
            </>
          ) : c.admin_note && <p className="meta">Note: {c.admin_note}</p>}
        </article>
      ))}
    </>
  )
}

export default function Admin() {
  const [tab, setTab] = useState('questions')
  return (
    <main>
      <h1>Admin</h1>
      <div className="tabs">
        <button className={tab === 'questions' ? 'on' : ''} onClick={() => setTab('questions')}>Questions</button>
        <button className={tab === 'challenges' ? 'on' : ''} onClick={() => setTab('challenges')}>Challenges</button>
      </div>
      {tab === 'questions' ? <Questions /> : <Challenges />}
    </main>
  )
}
