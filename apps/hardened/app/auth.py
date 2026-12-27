"""Login and access tokens. HARDENED: fixes F02, F03 and F04 (see Chapter 5)."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import verify_password
from app.settings import TOKEN_LIFETIME_MINUTES, jwt_secret
from app.validation import SafeText

router = APIRouter(prefix="/auth", tags=["auth"])

ALGORITHM = "HS256"
# F02 fix: the key comes from the environment and is checked at startup (app/settings.py).
SECRET_KEY = jwt_secret()


class LoginRequest(BaseModel):
    # Chapter 8: NUL bytes refused (422), not passed to the database (was a 500).
    username: SafeText = Field(min_length=1, max_length=100)
    password: SafeText = Field(min_length=1, max_length=200)


def create_token(user: User) -> str:
    # F03 fix: every token carries an expiry ("exp") 15 minutes ahead, and an issue time.
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_LIFETIME_MINUTES),
    }
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def read_token(token: str) -> dict:
    try:
        # "require" makes a token WITHOUT exp invalid too, not just an expired one.
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        # F04 fix: fail closed. A token that fails any check is rejected; there is no fallback.
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def get_current_user(
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> User:
    """Turn the 'Authorization: Bearer <token>' header into the logged-in user."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    claims = read_token(authorization.removeprefix("Bearer "))
    user = db.get(User, int(claims["sub"]))
    if user is None:
        raise HTTPException(status_code=401, detail="Unknown user")
    return user


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict[str, str]:
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"access_token": create_token(user), "token_type": "bearer"}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    """Who am I? Useful for checking which user a token really represents."""
    return {"id": user.id, "username": user.username, "role": user.role}
