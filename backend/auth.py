import logging
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import db
from config import SUPABASE_URL

ISSUER = f"{SUPABASE_URL}/auth/v1"
log = logging.getLogger("uvicorn.error")
jwks = jwt.PyJWKClient(f"{ISSUER}/.well-known/jwks.json", cache_keys=True)
bearer = HTTPBearer()


def token_user_id(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> UUID:
    # A plain function, so FastAPI runs the key lookup in a worker thread.
    token = credentials.credentials
    try:
        key = jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=ISSUER,
            options={"require": ["exp", "sub"]},
        )
        return UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as error:
        log.warning("Cannot fetch signing keys from %s: %s", ISSUER, error)
        raise HTTPException(503, "Sign-in check is unavailable, try again")
    except (jwt.PyJWTError, ValueError) as error:
        # Logs the reason only, never the token.
        log.warning("Sign-in rejected (%s): %s. Expected issuer %s", type(error).__name__, error, ISSUER)
        raise HTTPException(401, "Invalid or expired sign-in")


async def current_user(user_id: UUID = Depends(token_user_id)) -> dict:
    # Role and status come from our database on every request, never from the token.
    row = await db.pool().fetchrow(
        "select id, role::text, status::text, full_name, phone, date_of_birth from profiles where id = $1", user_id
    )
    if row is None:
        raise HTTPException(403, "No profile for this account")
    if row["status"] != "active":
        raise HTTPException(403, "This account is not active")
    return dict(row)


async def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Admins only")
    return user
