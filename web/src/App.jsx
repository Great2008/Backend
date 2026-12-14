import { useEffect, useState } from 'react'
import { api, supabase } from './lib.js'
import Onboarding from './Onboarding.jsx'
import Study from './Study.jsx'

function SignIn() {
  const [isNew, setNew] = useState(false)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  async function send(event) {
    event.preventDefault()
    const { name, email, password } = Object.fromEntries(new FormData(event.target))
    setBusy(true)
    const { data, error } = isNew
      ? await supabase.auth.signUp({ email, password, options: { data: { full_name: name }, emailRedirectTo: location.origin } })
      : await supabase.auth.signInWithPassword({ email, password })
    setBusy(false)
    setNote(error ? error.message : isNew && !data.session ? 'Check your email to confirm your account, then sign in.' : '')
  }

  return (
    <main className="signin">
      <div className="hero">
        <img src="/mark-light.png" alt="" width="132" />
        <h1>Learn. Grow. Excel.</h1>
        <p>Practise for your UTME with KNOVA.</p>
      </div>
      <form className="card" onSubmit={send}>
        {isNew && <label>Full name<input name="name" required minLength={2} /></label>}
        <label>Email<input name="email" type="email" required /></label>
        <label>Password<input name="password" type="password" required minLength={8} /></label>
        <button disabled={busy}>{isNew ? 'Create account' : 'Sign in'}</button>
      </form>
      <p role="status">{note}</p>
      <button className="link" onClick={() => { setNew(!isNew); setNote('') }}>
        {isNew ? 'I already have an account' : 'Create a new account'}
      </button>
    </main>
  )
}

export default function App() {
  const [session, setSession] = useState()
  const [me, setMe] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session))
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next))
    return () => data.subscription.unsubscribe()
  }, [])

  const userId = session?.user.id
  const load = () => { setError(''); api('/me').then(setMe).catch((e) => setError(e.message)) }
  useEffect(() => { setMe(null); if (userId) load() }, [userId])

  let page
  if (session === undefined) page = <main><p>Loading…</p></main>
  else if (!session) page = <SignIn />
  else if (error) page = <main><p role="alert">{error}</p><button onClick={load}>Try again</button></main>
  else if (!me) page = <main><p>Loading your account…</p></main>
  else if (me.ready || me.role === 'admin') page = <Study />
  else page = <Onboarding me={me} onChange={setMe} />

  return (
    <>
      {session && <header>
        <strong><img src="/mark-light.png" alt="" width="40" />KNOVA</strong>
        {!(me?.ready || me?.role === 'admin') && <button onClick={() => supabase.auth.signOut()}>Sign out</button>}
      </header>}
      {page}
    </>
  )
}
