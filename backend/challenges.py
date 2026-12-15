import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import db
from auth import require_admin
from questions import audit

router = APIRouter(prefix="/api/admin/challenges", tags=["challenges"], dependencies=[Depends(require_admin)])


class Decision(BaseModel):
    note: str | None = Field(None, max_length=500)


@router.get("")
async def list_challenges(
    status: str = Query("pending", pattern="^(pending|accepted|rejected)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    # No student names or contact details are returned.
    rows = await db.pool().fetch(
        """select c.id, c.review_status, c.proposed_answer, c.reason, c.admin_note,
                  q.id as question_id, s.code as subject, t.name as topic, q.body, q.explanation, q.status::text as question_status,
                  (select json_object_agg(o.label, o.body) from question_options o where o.question_id = q.id) as options,
                  (select o.label from question_options o where o.question_id = q.id and o.is_correct) as correct
           from challenges c
           join attempt_questions aq on aq.id = c.attempt_question_id
           join questions q on q.id = aq.question_id
           join topics t on t.id = q.topic_id
           join subjects s on s.id = q.subject_id
           where c.review_status = $1
           order by c.id limit $2 offset $3""",
        status, limit, offset,
    )
    return [{**dict(r), "options": json.loads(r["options"] or "{}")} for r in rows]


async def locked_pending(conn, challenge_id: int):
    row = await conn.fetchrow(
        """select c.id, c.review_status, aq.id as slot_id, aq.attempt_id, aq.question_id
           from challenges c join attempt_questions aq on aq.id = c.attempt_question_id
           where c.id = $1 for update of c""",
        challenge_id,
    )
    if row is None:
        raise HTTPException(404, "Challenge not found")
    if row["review_status"] != "pending":
        raise HTTPException(409, "This challenge has already been reviewed")
    return row


@router.post("/{challenge_id}/accept")
async def accept(challenge_id: int, body: Decision, user: dict = Depends(require_admin)):
    """The question was faulty: the student gets the mark and the question is retired."""
    async with db.pool().acquire() as conn, conn.transaction():
        ch = await locked_pending(conn, challenge_id)
        await conn.execute("update attempt_questions set is_correct = true where id = $1", ch["slot_id"])
        await conn.execute("update attempts set score = least(score + 1, max_score) where id = $1", ch["attempt_id"])
        retired = await conn.fetchval(
            "update questions set status = 'retired' where id = $1 and status = 'published' returning id", ch["question_id"]
        )
        await conn.execute(
            "update challenges set review_status = 'accepted', reviewed_by = $2, reviewed_at = now(), admin_note = $3 where id = $1",
            challenge_id, user["id"], body.note,
        )
        await audit(conn, user["id"], "challenge_accept", ch["question_id"], {"challenge": challenge_id, "retired": bool(retired)})
    # Points are not recalculated. Adjust them by hand if the extra mark lifts the student over the pass mark.
    return {"ok": True, "mark_credited": True, "question_retired": bool(retired)}


@router.post("/{challenge_id}/reject")
async def reject(challenge_id: int, body: Decision, user: dict = Depends(require_admin)):
    """The question was fine: the answer stays marked wrong."""
    async with db.pool().acquire() as conn, conn.transaction():
        ch = await locked_pending(conn, challenge_id)
        await conn.execute(
            "update challenges set review_status = 'rejected', reviewed_by = $2, reviewed_at = now(), admin_note = $3 where id = $1",
            challenge_id, user["id"], body.note,
        )
        await audit(conn, user["id"], "challenge_reject", ch["question_id"], {"challenge": challenge_id})
    return {"ok": True}
