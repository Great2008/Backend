from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import db
from auth import current_user
from config import POLICY_VERSION

router = APIRouter(prefix="/api", tags=["accounts"])


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=100)
    phone: str | None = Field(None, pattern=r"^\+?[0-9]{10,15}$")
    date_of_birth: date | None = None


class GuardianRequest(BaseModel):
    guardian_name: str = Field(min_length=2, max_length=100)
    guardian_contact: str = Field(min_length=5, max_length=120)


class SubjectChoice(BaseModel):
    subject_ids: list[int]


def age_on(born: date, today: date) -> int:
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


async def account_view(user_id) -> dict:
    pool = db.pool()
    profile = await pool.fetchrow(
        "select id, role::text, full_name, phone, date_of_birth from profiles where id = $1", user_id
    )
    consents = await pool.fetch(
        "select consent_type, verified_at from consents where user_id = $1 and revoked_at is null and policy_version = $2",
        user_id,
        POLICY_VERSION,
    )
    subjects = await pool.fetch(
        "select s.id, s.code, s.name from user_subjects us join subjects s on s.id = us.subject_id where us.user_id = $1 order by s.id",
        user_id,
    )
    born = profile["date_of_birth"]
    is_minor = None if born is None else age_on(born, date.today()) < 18
    terms_ok = any(c["consent_type"] == "terms" for c in consents)
    guardian = [c for c in consents if c["consent_type"] == "guardian"]
    guardian_ok = any(c["verified_at"] for c in guardian)
    guardian_status = "not_needed" if is_minor is False else "verified" if guardian_ok else "pending" if guardian else "required"
    return {
        **dict(profile),
        "is_minor": is_minor,
        "terms_accepted": terms_ok,
        "guardian_consent": guardian_status,
        "subjects": [dict(s) for s in subjects],
        "ready": born is not None and terms_ok and (not is_minor or guardian_ok) and len(subjects) == 4,
    }


@router.get("/me")
async def get_me(user: dict = Depends(current_user)):
    return await account_view(user["id"])


@router.patch("/me")
async def update_me(body: ProfileUpdate, user: dict = Depends(current_user)):
    born = body.date_of_birth
    if born is not None:
        if not 5 <= age_on(born, date.today()) <= 100:
            raise HTTPException(422, "Enter a real date of birth")
        # Locked once set, so it cannot be changed to skip guardian consent.
        if user["date_of_birth"] not in (None, born):
            raise HTTPException(409, "Date of birth is already set. Contact support to correct it")
    await db.pool().execute(
        "update profiles set full_name = coalesce($2, full_name), phone = coalesce($3, phone), date_of_birth = coalesce(date_of_birth, $4) where id = $1",
        user["id"],
        body.full_name,
        body.phone,
        born,
    )
    return await account_view(user["id"])


@router.post("/me/consent/terms")
async def accept_terms(user: dict = Depends(current_user)):
    await db.pool().execute(
        "insert into consents (user_id, consent_type, policy_version, verified_at) select $1, 'terms', $2, now() where not exists (select 1 from consents where user_id = $1 and consent_type = 'terms' and policy_version = $2 and revoked_at is null)",
        user["id"],
        POLICY_VERSION,
    )
    return await account_view(user["id"])


@router.post("/me/consent/guardian")
async def request_guardian_consent(body: GuardianRequest, user: dict = Depends(current_user)):
    # Records the request only. verified_at stays empty until the guardian confirms.
    async with db.pool().acquire() as conn, conn.transaction():
        await conn.execute(
            "update consents set revoked_at = now() where user_id = $1 and consent_type = 'guardian' and verified_at is null and revoked_at is null",
            user["id"],
        )
        await conn.execute(
            "insert into consents (user_id, consent_type, policy_version, guardian_name, guardian_contact) values ($1, 'guardian', $2, $3, $4)",
            user["id"],
            POLICY_VERSION,
            body.guardian_name,
            body.guardian_contact,
        )
    return await account_view(user["id"])


@router.get("/subjects")
async def list_subjects():
    rows = await db.pool().fetch("select id, code, name, is_compulsory from subjects order by id")
    return [dict(r) for r in rows]


@router.put("/me/subjects")
async def choose_subjects(body: SubjectChoice, user: dict = Depends(current_user)):
    chosen = set(body.subject_ids)
    rows = await db.pool().fetch("select id, is_compulsory from subjects")
    known = {r["id"] for r in rows}
    compulsory = {r["id"] for r in rows if r["is_compulsory"]}
    if len(body.subject_ids) != 4 or len(chosen) != 4 or not chosen <= known or not compulsory <= chosen:
        raise HTTPException(422, "Choose exactly four different subjects, including Use of English")
    async with db.pool().acquire() as conn, conn.transaction():
        # Lock the profile so two requests cannot interleave.
        await conn.execute("select 1 from profiles where id = $1 for update", user["id"])
        await conn.execute("delete from user_subjects where user_id = $1", user["id"])
        await conn.executemany(
            "insert into user_subjects (user_id, subject_id) values ($1, $2)", [(user["id"], s) for s in chosen]
        )
    return await account_view(user["id"])
