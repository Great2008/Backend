from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

import accounts
import challenges
import db
import mocks
import questions
import quizzes
import sage
from auth import require_admin
from config import ALLOWED_ORIGINS


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.disconnect()


app = FastAPI(title="READS API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["Authorization", "Content-Type"], expose_headers=["Content-Disposition"])
app.include_router(accounts.router)
app.include_router(questions.router)
app.include_router(challenges.router)
app.include_router(quizzes.router)
app.include_router(mocks.router)
app.include_router(sage.router)


@app.get("/api/health")
async def health():
    await db.pool().fetchval("select 1")
    return {"ok": True}


@app.get("/api/admin/ping")
async def admin_ping(user: dict = Depends(require_admin)):
    return {"ok": True, "admin": str(user["id"])}
