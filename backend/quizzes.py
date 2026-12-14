from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import db
import quiz_rules as rules
from accounts import account_view
from auth import current_user

router = APIRouter(prefix="/api", tags=["quizzes"])


class Start(BaseModel):
    topic_id: int
    client_ref: UUID  # the app makes a new one for each quiz, so a retried request is not a second quiz


class Challenge(BaseModel):
    proposed_answer: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=10, max_length=1000)


class Answer(BaseModel):
    question_id: int
    option_id: int | None = None
    challenge: Challenge | None = None  # "None is correct"


class Submit(BaseModel):
    answers: list[Answer] = Field(max_length=50)


async def student(user: dict = Depends(current_user)) -> dict:
    # Admins can try quizzes without finishing onboarding.
    if user["role"] != "admin" and not (await account_view(user["id"]))["ready"]:
        raise HTTPException(403, "Finish setting up your account first")
    return user


@router.get("/topics")
async def topics(subject: str | None = None, user: dict = Depends(student)):
    rows = await db.pool().fetch(
        """select t.id, s.code as subject, t.name, count(q.id) as questions
           from topics t join subjects s on s.id = t.subject_id join questions q on q.topic_id = t.id and q.status = 'published'
           where ($1::text is null or s.code = upper($1))
             and ($2 or s.id in (select subject_id from user_subjects where user_id = $3))
           group by t.id, s.code, t.name order by s.code, t.position, t.name""",
        subject, user["role"] == "admin", user["id"],
    )
    return [dict(r) for r in rows]


async def quiz_view(conn, attempt) -> dict:
    """Questions for an open quiz. Answers and explanations appear only after submitting."""
    done = attempt["submitted_at"] is not None
    rows = await conn.fetch(
        """select aq.question_id, q.body, q.explanation, aq.selected_option_id, aq.is_correct,
                  o.id as option_id, o.label, o.body as option_body, o.is_correct as option_correct,
                  exists (select 1 from challenges c where c.attempt_question_id = aq.id) as challenged
           from attempt_questions aq join questions q on q.id = aq.question_id join question_options o on o.question_id = q.id
           where aq.attempt_id = $1 order by aq.position, o.label""",
        attempt["id"],
    )
    questions = {}
    for r in rows:
        item = questions.setdefault(r["question_id"], {"question_id": r["question_id"], "body": r["body"], "options": []})
        item["options"].append({"id": r["option_id"], "label": r["label"], "body": r["option_body"]})
        if done:
            item.update(explanation=r["explanation"], selected_option_id=r["selected_option_id"], is_correct=r["is_correct"], challenged=r["challenged"])
            if r["option_correct"]:
                item["correct_option_id"] = r["option_id"]
    return {
        "attempt_id": attempt["id"],
        "expires_at": attempt["expires_at"],
        "submitted": done,
        "score": float(attempt["score"]) if done else None,
        "max_score": float(attempt["max_score"]) if done else None,
        "questions": list(questions.values()),
    }


@router.post("/quizzes")
async def start(body: Start, user: dict = Depends(student)):
    async with db.pool().acquire() as conn, conn.transaction():
        await conn.execute("select 1 from profiles where id = $1 for update", user["id"])
        same = await conn.fetchrow("select * from attempts where client_ref = $1", body.client_ref)
        if same:
            if same["user_id"] != user["id"]:
                raise HTTPException(409, "Use a new client_ref")
            return await quiz_view(conn, same)
        # An unfinished quiz is resumed, so questions cannot be re-rolled.
        open_attempt = await conn.fetchrow(
            "select * from attempts where user_id = $1 and topic_id = $2 and kind = 'topic_quiz' and submitted_at is null and expires_at > now() order by id desc limit 1",
            user["id"], body.topic_id,
        )
        if open_attempt:
            return await quiz_view(conn, open_attempt)
        ids = await conn.fetch(
            """select q.id from questions q where q.topic_id = $1 and q.status = 'published'
                 and ($2 or q.subject_id in (select subject_id from user_subjects where user_id = $3))
               order by random() limit $4""",
            body.topic_id, user["role"] == "admin", user["id"], rules.QUIZ_SIZE,
        )
        if not ids:
            raise HTTPException(404, "No questions available for this topic")
        expires = datetime.now(timezone.utc) + timedelta(seconds=len(ids) * rules.SECONDS_PER_QUESTION)
        attempt = await conn.fetchrow(
            "insert into attempts (user_id, kind, topic_id, client_ref, expires_at) values ($1, 'topic_quiz', $2, $3, $4) returning *",
            user["id"], body.topic_id, body.client_ref, expires,
        )
        await conn.executemany(
            "insert into attempt_questions (attempt_id, question_id, position) values ($1, $2, $3)",
            [(attempt["id"], r["id"], n) for n, r in enumerate(ids, start=1)],
        )
        return await quiz_view(conn, attempt)


@router.post("/quizzes/{attempt_id}/submit")
async def submit(attempt_id: int, body: Submit, user: dict = Depends(student)):
    answers = {a.question_id: a for a in body.answers}
    if len(answers) != len(body.answers):
        raise HTTPException(422, "Answer each question once")
    if sum(a.challenge is not None for a in body.answers) > rules.MAX_CHALLENGES:
        raise HTTPException(422, f"At most {rules.MAX_CHALLENGES} challenges per quiz")

    async with db.pool().acquire() as conn, conn.transaction():
        # One lock per student keeps the daily cap and double submissions safe.
        await conn.execute("select 1 from profiles where id = $1 for update", user["id"])
        attempt = await conn.fetchrow("select * from attempts where id = $1 and user_id = $2 and kind = 'topic_quiz'", attempt_id, user["id"])
        if not attempt:
            raise HTTPException(404, "Quiz not found")
        if attempt["submitted_at"]:
            return {**await quiz_view(conn, attempt), "points": None}

        rows = await conn.fetch(
            """select aq.id, aq.question_id, o.id as option_id, o.is_correct
               from attempt_questions aq join question_options o on o.question_id = aq.question_id where aq.attempt_id = $1""",
            attempt_id,
        )
        slots, options = {}, {}
        for r in rows:
            slots[r["question_id"]] = r["id"]
            options.setdefault(r["question_id"], {})[r["option_id"]] = r["is_correct"]
        for question_id, a in answers.items():
            if question_id not in slots or (a.option_id is not None and a.option_id not in options[question_id]):
                raise HTTPException(422, "An answer does not belong to this quiz")

        correct = 0
        for question_id, slot in slots.items():
            a = answers.get(question_id)
            # A challenged question earns no mark until an admin reviews it.
            chosen = None if a is None or a.challenge else a.option_id
            right = chosen is not None and options[question_id][chosen]
            correct += right
            await conn.execute(
                "update attempt_questions set selected_option_id = $2, is_correct = $3, answered_at = now() where id = $1",
                slot, chosen, right,
            )
            if a and a.challenge:
                await conn.execute(
                    "insert into challenges (attempt_question_id, proposed_answer, reason) values ($1, $2, $3)",
                    slot, a.challenge.proposed_answer, a.challenge.reason,
                )

        late = datetime.now(timezone.utc) > attempt["expires_at"] + timedelta(seconds=rules.GRACE_SECONDS)
        recent = await conn.fetchval(
            "select exists (select 1 from attempts where user_id = $1 and topic_id = $2 and id <> $3 and submitted_at > now() - make_interval(hours => $4))",
            user["id"], attempt["topic_id"], attempt_id, rules.RETRY_COOLDOWN_HOURS,
        )
        earned = await conn.fetchval(
            "select coalesce(sum(amount), 0) from points_ledger where user_id = $1 and amount > 0 and created_at >= date_trunc('day', now() at time zone 'Africa/Lagos') at time zone 'Africa/Lagos'",
            user["id"],
        )
        points, why = rules.reward(correct, len(slots), late=late, recent_retake=recent, earned_today=earned)
        attempt = await conn.fetchrow(
            "update attempts set submitted_at = now(), score = $2, max_score = $3 where id = $1 returning *",
            attempt_id, correct, len(slots),
        )
        if points:
            added = await conn.fetchval(
                "insert into points_ledger (user_id, amount, reason, topic_id, attempt_id, idempotency_key) values ($1, $2, 'topic_pass', $3, $4, $5) on conflict do nothing returning id",
                user["id"], points, attempt["topic_id"], attempt_id, f"topic_pass:{user['id']}:{attempt['topic_id']}",
            )
            if not added:
                points, why = 0, "already_rewarded"
        return {**await quiz_view(conn, attempt), "points": {"awarded": points, "reason": why}}


@router.get("/me/points")
async def points(user: dict = Depends(current_user)):
    balance = await db.pool().fetchval("select coalesce(sum(amount), 0) from points_ledger where user_id = $1", user["id"])
    history = await db.pool().fetch(
        "select l.amount, l.reason::text, t.name as topic, l.created_at from points_ledger l left join topics t on t.id = l.topic_id where l.user_id = $1 order by l.id desc limit 50",
        user["id"],
    )
    return {"balance": balance, "history": [dict(r) for r in history]}
