import { useEffect, useState } from 'react'
import { api, supabase } from './lib.js'

// Floating button that opens a board of tiles.
export function Menu({ points, go, isAdmin }) {
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!open) return
    const close = (e) => e.key === 'Escape' && setOpen(false)
    addEventListener('keydown', close)
    return () => removeEventListener('keydown', close)
  }, [open])

  const pick = (view) => { setOpen(false); go(view); scrollTo(0, 0) }

  return (
    <>
      {open && (
        <div className="sheet" onClick={() => setOpen(false)}>
          <nav className="tiles" aria-label="Menu" onClick={(e) => e.stopPropagation()}>
            <button className="tile big" autoFocus onClick={() => pick('home')}>Practise<small>Topic quizzes</small></button>
            <button className="tile gold" onClick={() => pick('points')}>{points}<small>points</small></button>
            <button className="tile green" onClick={() => pick('me')}>Profile<small>Your subjects</small></button>
            <button className="tile purple" onClick={() => pick('mock')}>Mock exam<small>Timed practice</small></button>
            <button className="tile gold" onClick={() => pick('sage')}>SAGE<small>Revise mistakes</small></button>
            {isAdmin && <button className="tile admin" onClick={() => pick('admin')}>Admin<small>Questions and challenges</small></button>}
            <button className="tile wide" onClick={() => supabase.auth.signOut()}>Sign out</button>
          </nav>
        </div>
      )}
      <button className={`fab ${open ? 'open' : ''}`} aria-expanded={open} aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen(!open)}>
        <i /><i /><i /><i />
      </button>
    </>
  )
}

export function Points({ balance }) {
  const [history, setHistory] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api('/me/points').then((p) => setHistory(p.history)).catch((e) => setError(e.message)) }, [])

  return (
    <main>
      <h1>{balance} points</h1>
      <p role="alert">{error}</p>
      {history?.length === 0 && <p>Pass a quiz with 5 or more questions to earn your first points.</p>}
      <ol className="trail">
        {history?.map((h, n) => (
          <li key={n}><strong>+{h.amount}</strong> {h.topic}<small>{new Date(h.created_at).toLocaleDateString('en-NG', { dateStyle: 'medium' })}</small></li>
        ))}
      </ol>
    </main>
  )
}

export function Profile() {
  const [me, setMe] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api('/me').then(setMe).catch((e) => setError(e.message)) }, [])

  return (
    <main>
      <h1>{me?.full_name || 'Your profile'}</h1>
      <p role="alert">{error}</p>
      <h2>Your subjects</h2>
      {me?.subjects.length === 0 && <p>No subjects chosen on this account.</p>}
      <ul className="chips">{me?.subjects.map((s) => <li key={s.id}>{s.name}</li>)}</ul>
    </main>
  )
}
