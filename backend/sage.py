from fastapi import APIRouter, Depends

import db
from quizzes import student

router = APIRouter(prefix="/api/sage", tags=["sage"])

# The student's latest answer to each question. Challenges still waiting for review are hidden,
# and questions in a quiz or mock that is still running are hidden so answers cannot leak.
LATEST = """
with latest as (
  select distinct on (aq.question_id) aq.question_id, aq.selected_option_id, aq.is_correct,
         exists (select 1 from challenges c where c.attempt_question_id = aq.id and c.review_status = 'pending') as challenged,
         exists (select 1 from challenges c where c.attempt_question_id = aq.id) as had_challenge
  from attempt_questions aq join attempts a on a.id = aq.attempt_id
  where a.user_id = $1 and a.submitted_at is not null
  order by aq.question_id, a.submitted_at desc
)
select t.id as topic_id, s.code as subject, t.name as topic, q.id as question_id, q.body, q.explanation, l.is_correct,
       coalesce((select o.label || '. ' || o.body from question_options o where o.id = l.selected_option_id),
                case when l.had_challenge then 'None is correct (your challenge was not accepted)' end) as your_answer,
       (select o.label || '. ' || o.body from question_options o where o.question_id = q.id and o.is_correct) as correct_answer
from latest l
join questions q on q.id = l.question_id and q.status = 'published'
join topics t on t.id = q.topic_id
join subjects s on s.id = q.subject_id
where not l.challenged
  and not exists (
    select 1 from attempt_questions aq join attempts a on a.id = aq.attempt_id
    where a.user_id = $1 and a.submitted_at is null and a.expires_at > now() and aq.question_id = q.id
  )
order by q.id
"""


@router.get("/review")
async def review(user: dict = Depends(student)):
    rows = await db.pool().fetch(LATEST, user["id"])
    topics, missed = {}, []
    for r in rows:
        topic = topics.setdefault(r["topic_id"], {"topic_id": r["topic_id"], "subject": r["subject"], "name": r["topic"], "answered": 0, "correct": 0})
        topic["answered"] += 1
        if r["is_correct"]:
            topic["correct"] += 1
        else:
            missed.append({k: r[k] for k in ("question_id", "topic", "body", "explanation", "your_answer", "correct_answer")})
    weak = [t for t in topics.values() if t["correct"] < t["answered"]]
    weak.sort(key=lambda t: t["correct"] / t["answered"])
    return {"answered": len(rows), "weak_topics": weak[:5], "missed": missed[:20]}
