from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import db
import quiz_rules as rules
from quizzes import quiz_view, student

router = APIRouter(prefix="/api/mocks", tags=["mocks"])


class Start(BaseModel):
    size: Literal["short", "full"]
    client_ref: UUID


class Answer(BaseModel):
    question_id: int
    option_id: int


class Submit(BaseModel):
    answers: list[Answer] = Field(max_length=200)


async def view(conn, attempt) -> dict:
    result = await quiz_view(conn, attempt)
    rows = await conn.fetch(
        "select aq.question_id, s.name, aq.is_correct from attempt_questions aq join questions q on q.id = aq.question_id join subjects s on s.id = q.subject_id where aq.attempt_id = $1",
        attempt["id"],
    )
    names = {r["question_id"]: r["name"] for r in rows}
    for question in result["questions"]:
        question["subject"] = names[question["question_id"]]
    if result["submitted"]:
        # Each subject counts for 100 marks, so four subjects make 400.
        marks = {}
        for r in rows:
            marks.setdefault(r["name"], []).append(bool(r["is_correct"]))
        result["subjects"] = [{"name": n, "marks": round(100 * sum(m) / len(m))} for n, m in marks.items()]
    return result


@router.post("")
async def start(body: Start, user: dict = Depends(student)):
    size = rules.MOCK_SIZES[body.size]
    async with db.pool().acquire() as conn, conn.transaction():
        await conn.execute("select 1 from profiles where id = $1 for update", user["id"])
        # An unfinished mock is always resumed.
        attempt = await conn.fetchrow(
            "select * from attempts where user_id = $1 and kind = 'mock' and submitted_at is null and (expires_at > now() or client_ref = $2) order by id desc limit 1",
            user["id"], body.client_ref,
        )
        if attempt:
            return await view(conn, attempt)
        subjects = await conn.fetch(
            "select s.id, s.code from subjects s where $1 or s.id in (select subject_id from user_subjects where user_id = $2) order by s.id",
            user["role"] == "admin", user["id"],
        )
        ids = []
        for subject in subjects:
            wanted = size["english"] if subject["code"] == "ENG" else size["other"]
            ids += await conn.fetch("select id from questions where subject_id = $1 and status = 'published' order by random() limit $2", subject["id"], wanted)
        if not ids:
            raise HTTPException(404, "No questions available for a mock yet")
        expires = datetime.now(timezone.utc) + timedelta(minutes=size["minutes"])
        attempt = await conn.fetchrow(
            "insert into attempts (user_id, kind, client_ref, expires_at) values ($1, 'mock', $2, $3) returning *",
            user["id"], body.client_ref, expires,
        )
        await conn.executemany(
            "insert into attempt_questions (attempt_id, question_id, position) values ($1, $2, $3)",
            [(attempt["id"], r["id"], n) for n, r in enumerate(ids, start=1)],
        )
        return await view(conn, attempt)


@router.post("/{attempt_id}/submit")
async def submit(attempt_id: int, body: Submit, user: dict = Depends(student)):
    chosen = {a.question_id: a.option_id for a in body.answers}
    async with db.pool().acquire() as conn, conn.transaction():
        await conn.execute("select 1 from profiles where id = $1 for update", user["id"])
        attempt = await conn.fetchrow("select * from attempts where id = $1 and user_id = $2 and kind = 'mock'", attempt_id, user["id"])
        if not attempt:
            raise HTTPException(404, "Mock not found")
        if attempt["submitted_at"]:
            return await view(conn, attempt)
        # Answers that arrive after the grace period are not counted.
        late = datetime.now(timezone.utc) > attempt["expires_at"] + timedelta(seconds=rules.GRACE_SECONDS)
        rows = await conn.fetch(
            "select aq.id, aq.question_id, o.id as option_id, o.is_correct from attempt_questions aq join question_options o on o.question_id = aq.question_id where aq.attempt_id = $1",
            attempt_id,
        )
        updates = {r["id"]: (r["id"], None, False) for r in rows}
        for r in rows:
            if not late and chosen.get(r["question_id"]) == r["option_id"]:
                updates[r["id"]] = (r["id"], r["option_id"], r["is_correct"])
        await conn.executemany("update attempt_questions set selected_option_id = $2, is_correct = $3, answered_at = now() where id = $1", list(updates.values()))
        correct = sum(u[2] for u in updates.values())
        attempt = await conn.fetchrow("update attempts set submitted_at = now(), score = $2, max_score = $3 where id = $1 returning *", attempt_id, correct, len(updates))
        return {**await view(conn, attempt), "late": late}
