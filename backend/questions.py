import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

import db
from auth import require_admin
from question_sheet import SheetError, build_template, parse_sheet

router = APIRouter(prefix="/api/admin/questions", tags=["question bank"], dependencies=[Depends(require_admin)])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_BYTES = 2 * 1024 * 1024


class Ids(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class QuestionEdit(BaseModel):
    body: str | None = Field(None, min_length=1)
    explanation: str | None = Field(None, min_length=1)
    source: str | None = Field(None, min_length=1)
    usage_rights: str | None = Field(None, min_length=1)
    options: dict[str, str] | None = None  # {"A": "...", "B": "...", "C": "...", "D": "..."}
    correct: str | None = Field(None, pattern="^[ABCD]$")


async def audit(conn, actor, action: str, entity_id, details: dict) -> None:
    await conn.execute(
        "insert into audit_log (actor_id, action, entity_type, entity_id, details) values ($1, $2, 'question', $3, $4::jsonb)",
        actor, action, str(entity_id), json.dumps(details),
    )


@router.get("/template")
async def template():
    rows = await db.pool().fetch("select code, name from subjects order by id")
    data = build_template([(r["code"], r["name"]) for r in rows])
    return Response(data, media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="reads_questions.xlsx"'})


@router.post("/upload")
async def upload(file: UploadFile, user: dict = Depends(require_admin)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 2 MB")
    subjects = {r["code"]: r["id"] for r in await db.pool().fetch("select id, code from subjects")}
    try:
        rows = parse_sheet(data, set(subjects))
    except SheetError as error:
        raise HTTPException(422, {"errors": error.errors[:50], "total": len(error.errors)})

    added, skipped, topics = 0, 0, {}
    async with db.pool().acquire() as conn, conn.transaction():
        for row in rows:
            subject_id = subjects[row["subject_code"]]
            key = (subject_id, row["topic"])
            if key not in topics:
                topics[key] = await conn.fetchval(
                    "insert into topics (subject_id, name) values ($1, $2) on conflict (subject_id, name) do update set name = excluded.name returning id",
                    *key,
                )
            options = [row[f"option_{x}"] for x in "abcd"]
            # Same wording AND same options counts as already uploaded.
            exists = await conn.fetchval(
                "select 1 from questions q where q.subject_id = $1 and q.body = $2 and array(select o.body from question_options o where o.question_id = q.id order by o.label) = $3::text[]",
                subject_id, row["question"], options,
            )
            if exists:
                skipped += 1
                continue
            question_id = await conn.fetchval(
                "insert into questions (subject_id, topic_id, body, explanation, source, usage_rights, created_by) values ($1, $2, $3, $4, $5, $6, $7) returning id",
                subject_id, topics[key], row["question"], row["explanation"] or None, row["source"] or None, row["usage_rights"] or None, user["id"],
            )
            await conn.executemany(
                "insert into question_options (question_id, label, body, is_correct) values ($1, $2, $3, $4)",
                [(question_id, label, body, label == row["correct"]) for label, body in zip("ABCD", options)],
            )
            added += 1
        await audit(conn, user["id"], "upload", "batch", {"file": file.filename, "added": added, "skipped": skipped})
    return {"added_as_draft": added, "skipped_duplicates": skipped}


@router.get("")
async def list_questions(
    status: str = Query("draft", pattern="^(draft|published|retired)$"),
    subject: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    rows = await db.pool().fetch(
        """select q.id, s.code as subject, t.name as topic, q.body, q.explanation, q.source, q.usage_rights, q.status::text,
                  (select json_object_agg(o.label, o.body) from question_options o where o.question_id = q.id) as options,
                  (select o.label from question_options o where o.question_id = q.id and o.is_correct) as correct
           from questions q join subjects s on s.id = q.subject_id join topics t on t.id = q.topic_id
           where q.status = $1::content_status and ($2::text is null or s.code = upper($2))
           order by q.id limit $3 offset $4""",
        status, subject, limit, offset,
    )
    return [{**dict(r), "options": json.loads(r["options"] or "{}")} for r in rows]


@router.patch("/{question_id}")
async def edit_question(question_id: int, edit: QuestionEdit, user: dict = Depends(require_admin)):
    changes = edit.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(422, "Nothing to change")
    if edit.options is not None and (set(edit.options) != set("ABCD") or not all(v.strip() for v in edit.options.values()) or len(set(edit.options.values())) != 4):
        raise HTTPException(422, "Send four different, non-empty options labelled A to D")
    async with db.pool().acquire() as conn, conn.transaction():
        status = await conn.fetchval("select status::text from questions where id = $1 for update", question_id)
        if status is None:
            raise HTTPException(404, "Question not found")
        # Published questions are never edited in place, so old attempts keep their meaning.
        if status != "draft":
            raise HTTPException(409, "Only drafts can be edited")
        await conn.execute(
            "update questions set body = coalesce($2, body), explanation = coalesce($3, explanation), source = coalesce($4, source), usage_rights = coalesce($5, usage_rights) where id = $1",
            question_id, edit.body, edit.explanation, edit.source, edit.usage_rights,
        )
        for label, body in (edit.options or {}).items():
            await conn.execute("update question_options set body = $3 where question_id = $1 and label = $2", question_id, label, body)
        if edit.correct:
            await conn.execute("update question_options set is_correct = false where question_id = $1", question_id)
            await conn.execute("update question_options set is_correct = true where question_id = $1 and label = $2", question_id, edit.correct)
        await audit(conn, user["id"], "edit", question_id, changes)
    return {"ok": True}


@router.post("/publish")
async def publish(body: Ids, user: dict = Depends(require_admin)):
    async with db.pool().acquire() as conn, conn.transaction():
        rows = await conn.fetch(
            """update questions q set status = 'published'
               where q.id = any($1::bigint[]) and q.status = 'draft'
                 and q.explanation is not null and q.source is not null and q.usage_rights is not null
                 and (select count(*) from question_options o where o.question_id = q.id) = 4
                 and (select count(*) from question_options o where o.question_id = q.id and o.is_correct) = 1
               returning q.id""",
            body.ids,
        )
        done = [r["id"] for r in rows]
        for question_id in done:
            await audit(conn, user["id"], "publish", question_id, {})
    # Anything not published is missing explanation, source or usage rights, or is not a draft.
    return {"published": done, "not_published": sorted(set(body.ids) - set(done))}


@router.post("/{question_id}/retire")
async def retire(question_id: int, user: dict = Depends(require_admin)):
    async with db.pool().acquire() as conn, conn.transaction():
        if not await conn.fetchval("update questions set status = 'retired' where id = $1 and status <> 'retired' returning id", question_id):
            raise HTTPException(404, "Question not found or already retired")
        await audit(conn, user["id"], "retire", question_id, {})
    return {"ok": True}
