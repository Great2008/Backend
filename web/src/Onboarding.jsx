import { useEffect, useState } from 'react'
import { api } from './lib.js'

export default function Onboarding({ me, onChange }) {
  const [subjects, setSubjects] = useState([])
  const [picked, setPicked] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    api('/subjects').then((list) => {
      setSubjects(list)
      setPicked(list.filter((s) => s.is_compulsory).map((s) => s.id))
    }).catch((e) => setError(e.message))
  }, [])

  async function save(path, method, body) {
    setError('')
    try { onChange(await api(path, method, body)) } catch (e) { setError(e.message) }
  }
  const fields = (event) => { event.preventDefault(); return Object.fromEntries(new FormData(event.target)) }
  const toggle = (id) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id])

  const stage = [me.date_of_birth, me.terms_accepted, me.guardian_consent !== 'required', me.subjects.length === 4].filter(Boolean).length

  let step
  if (!me.date_of_birth) step = (
    <form onSubmit={(e) => save('/me', 'PATCH', fields(e))}>
      <h1>When were you born?</h1>
      <p>You cannot change this later, so check it.</p>
      <label>Date of birth<input type="date" name="date_of_birth" required /></label>
      <button>Save date of birth</button>
    </form>
  )
  else if (!me.terms_accepted) step = (
    <section>
      <h1>Your data</h1>
      <p>READS stores your account details, answers and scores to run your lessons and rewards.</p>
      <button onClick={() => save('/me/consent/terms', 'POST')}>I agree</button>
    </section>
  )
  else if (me.guardian_consent === 'required') step = (
    <form onSubmit={(e) => save('/me/consent/guardian', 'POST', fields(e))}>
      <h1>Add a parent or guardian</h1>
      <p>You are under 18, so they need to approve your account.</p>
      <label>Their name<input name="guardian_name" required minLength={2} /></label>
      <label>Their email or phone<input name="guardian_contact" required minLength={5} /></label>
      <button>Save guardian</button>
    </form>
  )
  else if (me.subjects.length !== 4) step = (
    <section>
      <h1>Pick your four subjects</h1>
      {subjects.map((s) => (
        <label className="option" key={s.id}>
          <input type="checkbox" checked={picked.includes(s.id)} disabled={s.is_compulsory} onChange={() => toggle(s.id)} />
          {s.name}
        </label>
      ))}
      <button disabled={picked.length !== 4} onClick={() => save('/me/subjects', 'PUT', { subject_ids: picked })}>Save subjects</button>
    </section>
  )
  else step = (
    <section>
      <h1>Waiting for your guardian</h1>
      <p>Quizzes open once your parent or guardian approves your account.</p>
    </section>
  )

  return <main><progress value={stage} max="4" aria-label="Setup progress" />{step}<p role="alert">{error}</p></main>
}
