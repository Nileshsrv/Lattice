from datetime import datetime, timedelta, timezone

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import config
from ..db import get_db
from ..deps import SESSION_COOKIE, current_user
from ..models import AuthSession, User
from ..middleware import auth_limiter, client_ip
from ..security import hash_password, new_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=8, max_length=200)


class Registration(Credentials):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    invite_code: str = Field(default="", max_length=200)


def _start_session(db: Session, response: Response, user: User) -> None:
    token = new_token()
    db.add(
        AuthSession(
            token=token,
            user_id=user.id,
            expires_at=datetime.now(timezone.utc)
            + timedelta(hours=config.SESSION_TTL_HOURS),
        )
    )
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
        max_age=config.SESSION_TTL_HOURS * 3600,
    )


@router.get("/config")
def auth_config():
    """What the sign-in screen needs to know about the sign-up policy."""
    return {
        "signup": "closed" if not config.ALLOW_SIGNUP else ("invite" if config.SIGNUP_CODE else "open")
    }


@router.post("/register")
def register(
    body: Registration, request: Request, response: Response, db: Session = Depends(get_db)
):
    auth_limiter.check(f"register:{client_ip(request)}")
    if not config.ALLOW_SIGNUP:
        raise HTTPException(403, "sign-up is closed on this workspace")
    if config.SIGNUP_CODE and not hmac.compare_digest(
        body.invite_code.strip().encode(), config.SIGNUP_CODE.encode()
    ):
        raise HTTPException(403, "a valid invite code is required to sign up")
    existing = db.query(User).filter(User.username == body.username).one_or_none()
    if existing is not None:
        raise HTTPException(409, "username already exists")
    user = User(username=body.username, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    _start_session(db, response, user)
    return {"id": user.id, "username": user.username}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    auth_limiter.check(f"login:{client_ip(request)}")
    user = db.query(User).filter(User.username == body.username).one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "invalid username or password")
    _start_session(db, response, user)
    return {"id": user.id, "username": user.username}


@router.post("/logout")
def logout(response: Response, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    db.commit()
    response.delete_cookie(SESSION_COOKIE, secure=config.COOKIE_SECURE, httponly=True, samesite="lax")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "username": user.username}
