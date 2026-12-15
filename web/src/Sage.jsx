import { useEffect, useState } from 'react'
import { api } from './lib.js'

export default function Sage({ practise, startError }) {
  const [review, setReview] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api('/sage/review').then(setReview).catch((e) => setError(e.message)) }, [])

  return (
    <main>
      <h1>SAGE</h1>
      <p role="alert">{error || startError}</p>
      {!review && !error && <p>Checking your answers…</p>}
      {review?.answered === 0 && <p>Submit a quiz or mock and SAGE will show you what to revise.</p>}
      {review?.answered > 0 && review.missed.length === 0 && <p>No missed questions to revise. Keep practising.</p>}
      {review?.weak_topics.length > 0 && <h2>Work on these</h2>}
      {review?.weak_topics.map((t) => (
        <button className="topic" key={t.topic_id} onClick={() => practise(t.topic_id)}>
          <strong>{t.name}</strong>
          <span>{t.correct} of {t.answered} correct</span>
        </button>
      ))}
      {review?.missed.length > 0 && <h2>Questions you missed</h2>}
      {review?.missed.map((q) => (
        <details key={q.question_id}>
          <summary className="body">{q.body}</summary>
          <p className="option wrong">Your answer: {q.your_answer || 'Not answered'}</p>
          <p className="option right">Correct: {q.correct_answer}</p>
          <p>{q.explanation}</p>
        </details>
      ))}
    </main>
  )
}
