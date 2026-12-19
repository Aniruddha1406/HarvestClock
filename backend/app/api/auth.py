"""JWT access and rotating, server-side refresh sessions."""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, EmailStr, Field, SecretStr

from ..database.accounts import Accounts
from ..database.errors import Conflict
from ..database.factory import get_repository
from ..database.repository import FarmRepository

PATH = "/api/v1/auth"
ALGORITHM = "HS256"
REFRESH_SECONDS = 7 * 24 * 3600
TOKEN_PATTERN = re.compile(r"([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")
passwords = PasswordHasher()


@dataclass(frozen=True)
class Settings:
    secret: str
    issuer: str
    audience: str
    ttl: int
    secure: bool
    same_site: Literal["lax", "strict", "none"]

    @property
    def cookie(self) -> str:
        return "__Secure-harvestclock_refresh" if self.secure else "harvestclock_refresh"


def settings() -> Settings:
    secret = os.getenv("JWT_SIGNING_SECRET", "")
    issuer = os.getenv("JWT_ISSUER", "harvestclock")
    audience = os.getenv("JWT_AUDIENCE", "harvestclock-web")
    secure = os.getenv("AUTH_COOKIE_SECURE", "true").lower()
    same_site = os.getenv("AUTH_COOKIE_SAMESITE", "lax").lower()
    ttl = os.getenv("JWT_ACCESS_SECONDS", "600")
    if (
        len(secret.encode()) < 32 or not issuer or not audience
        or secure not in {"true", "false"} or same_site not in {"lax", "strict", "none"}
        or (secure == "false" and same_site == "none")
        or len(ttl) > 4 or not ttl.isascii() or not ttl.isdecimal() or not 1 <= int(ttl) <= 900
    ):
        raise HTTPException(503, "Authentication is not configured.")
    return Settings(secret, issuer, audience, int(ttl), secure == "true", same_site)


class Credentials(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)


class PublicUser(BaseModel):
    id: str
    email: str


class SessionResponse(BaseModel):
    access_token: str
    user: PublicUser


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validated(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Enter a valid email and a password of 1–128 characters.") from None

        return validated


router = APIRouter(prefix=PATH, include_in_schema=False, route_class=AuthRoute)


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin not in request.app.state.auth_origins or request.headers.get("x-harvestclock-csrf") != "1":
        raise HTTPException(403, "Request origin could not be verified.")
    if not settings().secure and urlsplit(origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(503, "Insecure authentication cookies are restricted to local development.")


def unauthorized(detail: str = "Sign in to continue.") -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"})


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


def claims(request: Request, cfg: Settings, accounts: Accounts) -> dict:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized()
    try:
        payload = jwt.decode(
            token, cfg.secret, algorithms=[ALGORITHM], issuer=cfg.issuer, audience=cfg.audience,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "sid"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized("Access session is invalid or expired.") from None
    sid = payload["sid"]
    if not isinstance(sid, str) or not re.fullmatch(r"[0-9a-f]{32}", sid):
        raise unauthorized()
    raw = accounts.session(sid)
    if not raw:
        raise unauthorized()
    session = json.loads(raw)
    if session.get("revoked") or session["expires"] <= time.time() or session["user"]["id"] != payload["sub"]:
        raise unauthorized()
    return session["user"]


def current_user(request: Request, repo: FarmRepository = Depends(get_repository)) -> PublicUser:
    if not request.headers.get("authorization"):
        raise unauthorized()
    return PublicUser(**claims(request, settings(), Accounts(repo.store)))


def authorized_repository(
    user: PublicUser = Depends(current_user), repo: FarmRepository = Depends(get_repository),
) -> FarmRepository:
    return FarmRepository(repo.store, owner_id=user.id)


def issue(response: Response, cfg: Settings, sid: str, secret: str, session: dict) -> SessionResponse:
    now = int(time.time())
    user = PublicUser(**session["user"])
    token = jwt.encode(
        {"sub": user.id, "sid": sid, "iss": cfg.issuer, "aud": cfg.audience,
         "iat": now, "exp": min(now + cfg.ttl, session["expires"])},
        cfg.secret, algorithm=ALGORITHM,
    )
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(cfg.cookie, f"{sid}.{secret}", max_age=max(0, session["expires"] - now),
                        path=PATH, httponly=True, secure=cfg.secure, samesite=cfg.same_site)
    return SessionResponse(access_token=token, user=user)


def start(response: Response, cfg: Settings, accounts: Accounts, email: str, user_id: str) -> SessionResponse:
    sid, secret = uuid4().hex, secrets.token_urlsafe(32)
    session = {"user": {"id": user_id, "email": email}, "digest": digest(secret),
               "expires": int(time.time()) + REFRESH_SECONDS}
    accounts.create_session(sid, session)
    return issue(response, cfg, sid, secret, session)


@router.post("/register", status_code=201, dependencies=[Depends(check_origin)])
def register(body: Credentials, response: Response, repo: FarmRepository = Depends(get_repository)):
    cfg = settings()
    password = body.password.get_secret_value()
    if len(password) < 12:
        raise HTTPException(422, "Choose a password with at least 12 characters.")
    email, user_id = body.email.casefold(), uuid4().hex
    accounts = Accounts(repo.store)
    try:
        accounts.create_user(email, user_id, passwords.hash(password))
    except Conflict:
        raise HTTPException(409, "An account already exists for this email.") from None
    return start(response, cfg, accounts, email, user_id)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    return passwords.hash(secrets.token_urlsafe(32))


@router.post("/login", dependencies=[Depends(check_origin)])
def login(body: Credentials, response: Response, repo: FarmRepository = Depends(get_repository)):
    cfg = settings()
    email = body.email.casefold()
    accounts = Accounts(repo.store)
    user = accounts.user(email)
    try:
        matches = passwords.verify(user["password_hash"] if user else dummy_hash(), body.password.get_secret_value())
    except VerifyMismatchError:
        matches = False
    if not user or not matches:
        raise unauthorized("Email or password is incorrect.")
    return start(response, cfg, accounts, email, user["id"])


def refresh_record(request: Request, cfg: Settings, accounts: Accounts):
    matched = TOKEN_PATTERN.fullmatch(request.cookies.get(cfg.cookie, ""))
    if not matched:
        return None
    sid, secret = matched.groups()
    raw = accounts.session(sid)
    if raw is None:
        return None
    session = json.loads(raw)
    if session.get("revoked") or session["expires"] <= time.time():
        return None
    return sid, raw, session, digest(secret)


@router.post("/refresh", dependencies=[Depends(check_origin)])
def refresh(request: Request, response: Response, repo: FarmRepository = Depends(get_repository)):
    cfg, accounts = settings(), Accounts(repo.store)
    record = refresh_record(request, cfg, accounts)
    if record:
        sid, raw, session, presented = record
        if hmac.compare_digest(session["digest"], presented):
            secret = secrets.token_urlsafe(32)
            updated = {**session, "previous_digest": session["digest"], "digest": digest(secret)}
            if accounts.change_session(sid, raw, updated):
                return issue(response, cfg, sid, secret, updated)
        elif hmac.compare_digest(session.get("previous_digest", ""), presented):
            accounts.change_session(sid, raw, {**session, "revoked": True})
    raise unauthorized("Refresh session is invalid or expired. Sign in again.")


@router.post("/logout", dependencies=[Depends(check_origin)])
def logout(request: Request, response: Response, repo: FarmRepository = Depends(get_repository)):
    cfg, accounts = settings(), Accounts(repo.store)
    for _ in range(3):
        record = refresh_record(request, cfg, accounts)
        if not record:
            break
        sid, raw, session, presented = record
        if not any(hmac.compare_digest(session.get(key, ""), presented) for key in ("digest", "previous_digest")):
            break
        if accounts.change_session(sid, raw, {**session, "revoked": True}):
            break
    else:
        raise HTTPException(409, "Session changed. Retry sign out.")
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie(cfg.cookie, path=PATH, httponly=True, secure=cfg.secure, samesite=cfg.same_site)
    return {"signed_out": True}


@router.get("/me")
def me(response: Response, user: PublicUser = Depends(current_user)) -> PublicUser:
    response.headers["Cache-Control"] = "no-store"
    return user
