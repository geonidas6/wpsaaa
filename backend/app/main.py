from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import unicodedata
from urllib.parse import urlsplit
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, select, func, text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://wpsass:wpsass@db:5432/wpsass")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://wpsass.it-sefako.com").rstrip("/")
PROVISIONER_TOKEN = os.environ.get("PROVISIONER_TOKEN", "")
SESSION_DAYS = 30
MAX_TOTAL_SITES = int(os.environ.get("MAX_TOTAL_SITES", "3"))
engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def now() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(default=False)
    is_disabled: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    impersonated_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    target_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_site_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LoginGuard(Base):
    __tablename__ = "login_guards"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Site(Base):
    __tablename__ = "sites"
    __table_args__ = (UniqueConstraint("user_id", "request_key", name="uq_site_request"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(63), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(16), default="fr_FR")
    reference_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="reserved")
    current_stage: Mapped[str] = mapped_column(String(160), default="Préparation du site")
    codex_thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    source_commit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resume_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    admin_credentials_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24), default="pending")
    payload: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class AdminUserUpdate(BaseModel):
    disabled: bool


class SiteIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=15, max_length=12000)
    language: str = Field(default="fr_FR", max_length=16)
    reference_url: str | None = Field(default=None, max_length=2048)


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=12000)


class JobResult(BaseModel):
    job_id: str
    status: str
    stage: str | None = None
    error: str | None = None
    reply: str | None = None
    thread_id: str | None = None
    source_commit: str | None = None


class SiteCredentialsIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=10, max_length=256)


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def valid_password(password: str, saved: str) -> bool:
    try:
        salt, expected = saved.split(":")
        return hmac.compare_digest(hash_password(password, salt=bytes.fromhex(salt)).split(":")[1], expected)
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sso_secret(site_id: str) -> str:
    return hmac.new(PROVISIONER_TOKEN.encode(), site_id.encode(), hashlib.sha256).hexdigest()


def preview_secret(site_id: str) -> str:
    return hmac.new(sso_secret(site_id).encode(), b"preview", hashlib.sha256).hexdigest()


def encrypt_site_credentials(site_id: str, username: str, password: str) -> str:
    key = hashlib.sha256((PROVISIONER_TOKEN + ":wp-admin-credentials").encode()).digest()
    nonce = secrets.token_bytes(12)
    payload = json.dumps({"username": username, "password": password}).encode()
    return base64.urlsafe_b64encode(nonce + AESGCM(key).encrypt(nonce, payload, site_id.encode())).decode()


def decrypt_site_credentials(site_id: str, encrypted: str) -> dict:
    key = hashlib.sha256((PROVISIONER_TOKEN + ":wp-admin-credentials").encode()).digest()
    raw = base64.urlsafe_b64decode(encrypted)
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], site_id.encode()))


def slugify(name: str) -> str:
    clean = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    clean = re.sub(r"[^a-z0-9]+", "-", clean).strip("-")[:44].strip("-")
    return clean or "site"


async def checked_reference_url(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and parsed.port in {None, 443}
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(422, "La référence doit être une adresse HTTPS publique")
    try:
        addresses = await asyncio.to_thread(socket.getaddrinfo, parsed.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
            raise ValueError("Non-public address")
    except (OSError, ValueError):
        raise HTTPException(422, "La référence doit être un site public accessible") from None
    return value


def site_json(site: Site) -> dict:
    return {
        "id": site.id, "name": site.name, "slug": site.slug,
        "url": f"https://{site.slug}.it-sefako.com", "description": site.description,
        "language": site.language, "status": site.status, "stage": site.current_stage,
        "revision": site.revision, "error": site.last_error,
        "source_commit": site.source_commit,
        "resume_status": site.resume_status,
        "created_at": site.created_at.isoformat(),
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not PROVISIONER_TOKEN or len(PROVISIONER_TOKEN) < 32:
        raise RuntimeError("PROVISIONER_TOKEN must be configured")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(sql_text("ALTER TABLE sites ADD COLUMN IF NOT EXISTS request_key varchar(100)"))
        await conn.execute(sql_text("CREATE UNIQUE INDEX IF NOT EXISTS uq_site_request ON sites (user_id, request_key)"))
        await conn.execute(sql_text("ALTER TABLE jobs ADD COLUMN IF NOT EXISTS lease_until timestamptz"))
        await conn.execute(sql_text("ALTER TABLE sites ADD COLUMN IF NOT EXISTS source_commit varchar(40)"))
        await conn.execute(sql_text("ALTER TABLE sites ADD COLUMN IF NOT EXISTS resume_status varchar(32)"))
        await conn.execute(sql_text("ALTER TABLE sites ADD COLUMN IF NOT EXISTS admin_credentials_ciphertext text"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin boolean NOT NULL DEFAULT false"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_disabled boolean NOT NULL DEFAULT false"))
        await conn.execute(sql_text("ALTER TABLE login_sessions ADD COLUMN IF NOT EXISTS impersonated_user_id varchar(36)"))
        await conn.execute(sql_text("UPDATE jobs SET lease_until = now() - interval '1 second' WHERE status = 'running' AND lease_until IS NULL"))
    yield
    await engine.dispose()


app = FastAPI(title="Wpsass", lifespan=lifespan)
static_path = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=static_path), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Frame-Options"] = "DENY"
    if request.method in {"POST", "PATCH", "PUT", "DELETE"} and (request.url.path == "/api/sites" or request.url.path.startswith("/api/sites/")):
        token = request.cookies.get("wpsass_session")
        if token:
            async with Session() as audit_session:
                login_session = await audit_session.scalar(select(LoginSession).where(LoginSession.token_hash == token_hash(token), LoginSession.expires_at > now()))
                if login_session and login_session.impersonated_user_id:
                    site_id = request.url.path.split("/")[3] if request.url.path.startswith("/api/sites/") else None
                    audit_session.add(AuditEvent(actor_user_id=login_session.user_id, action=f"impersonated_{request.method.lower()}_{response.status_code}", target_user_id=login_session.impersonated_user_id, target_site_id=site_id[:36] if site_id else None))
                    await audit_session.commit()
    return response


async def db():
    async with Session() as session:
        yield session


async def session_identity(session: Annotated[AsyncSession, Depends(db)], wpsass_session: str | None = Cookie(default=None)) -> tuple[User, User, LoginSession]:
    if not wpsass_session:
        raise HTTPException(401, "Connexion requise")
    login_session = await session.scalar(select(LoginSession).where(LoginSession.token_hash == token_hash(wpsass_session), LoginSession.expires_at > now()))
    if not login_session:
        raise HTTPException(401, "Session expirée")
    actor = await session.get(User, login_session.user_id)
    if not actor or actor.is_disabled:
        raise HTTPException(401, "Session expirée")
    effective = await session.get(User, login_session.impersonated_user_id) if login_session.impersonated_user_id and actor.is_admin else actor
    return actor, effective or actor, login_session


async def current_user(identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)]) -> User:
    return identity[1]


async def admin_actor(identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)]) -> User:
    if not identity[0].is_admin:
        raise HTTPException(403, "Administration réservée")
    return identity[0]


async def owned_site(site_id: str, user: User, session: AsyncSession) -> Site:
    site = await session.scalar(select(Site).where(Site.id == site_id, Site.user_id == user.id))
    if not site:
        raise HTTPException(404, "Site introuvable")
    return site


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != PUBLIC_URL:
        raise HTTPException(403, "Origine refusée")


def set_login_cookie(response: Response, token: str) -> None:
    response.set_cookie("wpsass_session", token, httponly=True, secure=True, samesite="lax", max_age=SESSION_DAYS * 86400, path="/")


@app.get("/health")
async def health(session: Annotated[AsyncSession, Depends(db)]):
    await session.scalar(select(func.count(User.id)))
    return {"service": "wpsass", "status": "ok"}


@app.get("/")
async def index():
    asset_hash = hashlib.sha256((static_path / "app.css").read_bytes() + (static_path / "app.js").read_bytes()).hexdigest()[:12]
    html = (static_path / "index.html").read_text().replace("__ASSET_VERSION__", asset_hash)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.head("/")
async def index_head():
    return Response(status_code=200, headers={"Cache-Control": "no-store"})


@app.post("/api/auth/signup")
async def signup(data: SignupIn, request: Request, response: Response, session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    email = data.email.lower().strip()
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:email))"), {"email": email})
    if await session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Un compte utilise déjà cette adresse")
    user = User(email=email, password_hash=hash_password(data.password))
    session.add(user)
    await session.flush()
    token = secrets.token_urlsafe(48)
    session.add(LoginSession(user_id=user.id, token_hash=token_hash(token), expires_at=now() + timedelta(days=SESSION_DAYS)))
    await session.commit()
    set_login_cookie(response, token)
    return {"id": user.id, "email": user.email}


@app.post("/api/auth/login")
async def login(data: LoginIn, request: Request, response: Response, session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    email = data.email.lower().strip()
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:email))"), {"email": email})
    guard_key = hmac.new(PROVISIONER_TOKEN.encode(), email.encode(), hashlib.sha256).hexdigest()
    guard = await session.get(LoginGuard, guard_key)
    if guard and guard.blocked_until and guard.blocked_until > now():
        raise HTTPException(429, "Trop de tentatives. Réessayez plus tard")
    user = await session.scalar(select(User).where(User.email == email))
    if not user or user.is_disabled or not valid_password(data.password, user.password_hash):
        if not guard:
            guard = LoginGuard(key=guard_key, failures=0, window_start=now())
            session.add(guard)
        if guard.window_start < now() - timedelta(minutes=15):
            guard.failures = 0
            guard.window_start = now()
        guard.failures += 1
        if guard.failures >= 8:
            guard.blocked_until = now() + timedelta(minutes=15)
        await session.commit()
        raise HTTPException(401, "Identifiants incorrects")
    if guard:
        await session.delete(guard)
    token = secrets.token_urlsafe(48)
    session.add(LoginSession(user_id=user.id, token_hash=token_hash(token), expires_at=now() + timedelta(days=SESSION_DAYS)))
    await session.commit()
    set_login_cookie(response, token)
    return {"id": user.id, "email": user.email}


@app.post("/api/auth/logout")
async def logout(request: Request, response: Response, session: Annotated[AsyncSession, Depends(db)], wpsass_session: str | None = Cookie(default=None)):
    check_origin(request)
    if wpsass_session:
        row = await session.scalar(select(LoginSession).where(LoginSession.token_hash == token_hash(wpsass_session)))
        if row:
            await session.delete(row)
            await session.commit()
    response.delete_cookie("wpsass_session")
    return {"ok": True}


@app.get("/api/me")
async def me(identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)]):
    actor, user, login_session = identity
    return {"id": user.id, "email": user.email, "is_admin": actor.is_admin, "impersonating": bool(login_session.impersonated_user_id), "actor_email": actor.email if login_session.impersonated_user_id else None}


@app.get("/api/sites")
async def list_sites(user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    rows = (await session.scalars(select(Site).where(Site.user_id == user.id).order_by(Site.created_at.desc()))).all()
    return [site_json(x) for x in rows]


@app.post("/api/sites", status_code=201)
async def create_site(data: SiteIn, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)], idempotency_key: str | None = Header(default=None)):
    check_origin(request)
    if idempotency_key and (len(idempotency_key) > 100 or not re.fullmatch(r"[A-Za-z0-9._-]+", idempotency_key)):
        raise HTTPException(422, "Identifiant de requête invalide")
    reference = await checked_reference_url(data.reference_url)
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(791245)"))
    if idempotency_key:
        existing = await session.scalar(select(Site).where(Site.user_id == user.id, Site.request_key == idempotency_key))
        if existing:
            return site_json(existing)
    if (await session.scalar(select(func.count(Site.id)))) >= MAX_TOTAL_SITES:
        raise HTTPException(503, "La capacité de création est momentanément atteinte")
    if (await session.scalar(select(func.count(Site.id)).where(Site.user_id == user.id))) >= 3:
        raise HTTPException(429, "Limite de trois sites par compte atteinte")
    base = slugify(data.name)
    reserved = {"wpsass", "ade", "www", "api", "admin", "preview", "mail", "ftp"}
    slug = base
    for i in range(1, 100):
        if slug not in reserved and not await session.scalar(select(Site.id).where(Site.slug == slug)):
            break
        slug = f"{base}-{i+1}"
    site = Site(user_id=user.id, name=data.name.strip(), slug=slug, description=data.description.strip(), language=data.language, reference_url=reference, request_key=idempotency_key)
    session.add(site)
    await session.flush()
    session.add(Job(site_id=site.id, kind="provision"))
    session.add(Event(site_id=site.id, kind="stage", text="Préparation du site"))
    await session.commit()
    return site_json(site)


@app.get("/api/sites/{site_id}")
async def get_site(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    return site_json(await owned_site(site_id, user, session))


@app.post("/api/sites/{site_id}/retry")
async def retry_site(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if site.status not in {"failed", "stopped"}:
        raise HTTPException(409, "Ce site n'a pas de tâche échouée à reprendre")
    latest = await session.scalar(select(Job).where(Job.site_id == site.id).order_by(Job.created_at.desc()).limit(1))
    if not latest or latest.status not in {"failed", "stopped"}:
        raise HTTPException(409, "Aucune tâche à reprendre")
    if latest.kind in {"stop", "start"}:
        raise HTTPException(409, "Cette opération nécessite l'administration")
    latest.status = "pending"
    site.status = "reserved" if latest.kind == "provision" else "building"
    site.last_error = None
    session.add(Event(site_id=site.id, kind="stage", text="Reprise du travail"))
    await session.commit()
    return site_json(site)


@app.post("/api/sites/{site_id}/wp-admin-ticket")
async def wp_admin_ticket(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if site.status in {"reserved", "provisioning"}:
        raise HTTPException(409, "WordPress est encore en préparation")
    data = {"site": site.id, "exp": int(now().timestamp()) + 60, "nonce": secrets.token_urlsafe(18)}
    payload = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(sso_secret(site.id).encode(), payload.encode(), hashlib.sha256).hexdigest()
    return {"url": f"https://{site.slug}.it-sefako.com/?wpsass_sso={payload}.{signature}"}


@app.post("/api/sites/{site_id}/admin-credentials")
async def reveal_site_credentials(site_id: str, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, user, _ = identity
    site = await owned_site(site_id, user, session)
    if not site.admin_credentials_ciphertext:
        raise HTTPException(409, "Les identifiants WordPress ne sont pas encore disponibles")
    credentials = decrypt_site_credentials(site.id, site.admin_credentials_ciphertext)
    session.add(AuditEvent(actor_user_id=actor.id, action="wordpress_credentials_revealed", target_user_id=user.id, target_site_id=site.id))
    await session.commit()
    return Response(content=json.dumps({"url": f"{site_json(site)['url']}/wp-admin/", **credentials}), media_type="application/json", headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@app.post("/api/sites/{site_id}/preview-ticket")
async def site_preview_ticket(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if site.status in {"reserved", "provisioning"}:
        raise HTTPException(409, "L'aperçu est encore en préparation")
    data = {"type": "preview_ticket", "site": site.id, "exp": int(now().timestamp()) + 60, "nonce": secrets.token_urlsafe(18)}
    payload = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(preview_secret(site.id).encode(), payload.encode(), hashlib.sha256).hexdigest()
    return {"url": f"https://{site.slug}.it-sefako.com/?wpsass_preview={payload}.{signature}"}


@app.get("/api/sites/{site_id}/messages")
async def messages(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    await owned_site(site_id, user, session)
    rows = (await session.scalars(select(Message).where(Message.site_id == site_id).order_by(Message.created_at, Message.id).limit(200))).all()
    return [{"id": x.id, "role": x.role, "content": x.content, "created_at": x.created_at.isoformat()} for x in rows]


@app.post("/api/sites/{site_id}/messages")
async def add_message(site_id: str, data: MessageIn, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    queued = await session.scalar(select(func.count(Job.id)).where(Job.site_id == site.id, Job.kind == "build", Job.status == "pending"))
    if queued >= 10:
        raise HTTPException(429, "Trop de demandes en attente pour ce site")
    msg = Message(site_id=site.id, role="user", content=data.content.strip())
    session.add(msg)
    session.add(Job(site_id=site.id, kind="build", payload=json.dumps({"message_id": msg.id})))
    session.add(Event(site_id=site.id, kind="message", text="Demande reçue"))
    await session.commit()
    return {"id": msg.id, "status": "queued"}


@app.get("/api/sites/{site_id}/events")
async def events(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)], last_event_id: int = 0, last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID")):
    await owned_site(site_id, user, session)
    if last_event_id_header is not None:
        try:
            last_event_id = max(last_event_id, int(last_event_id_header))
        except ValueError:
            raise HTTPException(422, "Identifiant d'événement invalide") from None
    last_event_id = max(0, last_event_id)

    async def stream():
        cursor = last_event_id
        while not await request.is_disconnected():
            async with Session() as s:
                rows = (await s.scalars(select(Event).where(Event.site_id == site_id, Event.id > cursor).order_by(Event.id).limit(100))).all()
            for item in rows:
                cursor = item.id
                yield f"id: {item.id}\ndata: {json.dumps({'kind': item.kind, 'text': item.text}, ensure_ascii=False)}\n\n"
            if not rows:
                yield ": keepalive\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def provisioner_auth(x_provisioner_token: str | None = Header(default=None)):
    if not x_provisioner_token or not hmac.compare_digest(x_provisioner_token, PROVISIONER_TOKEN):
        raise HTTPException(403, "Accès refusé")


@app.post("/internal/sites/{site_id}/admin-credentials")
async def store_site_credentials(site_id: str, data: SiteCredentialsIn, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    site.admin_credentials_ciphertext = encrypt_site_credentials(site_id, data.username, data.password)
    await session.commit()
    return {"ok": True}


@app.post("/internal/jobs/claim")
async def claim(_: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    async with session.begin():
        expired = (await session.scalars(select(Job).where(Job.status == "running", Job.lease_until < now()).with_for_update(skip_locked=True))).all()
        for stale in expired:
            stale.status = "pending"
            stale.lease_until = None
            stale.started_at = None
            session.add(Event(site_id=stale.site_id, kind="stage", text="Reprise après interruption"))
        row = await session.scalar(select(Job).where(Job.status == "pending").order_by(Job.created_at).with_for_update(skip_locked=True).limit(1))
        if not row:
            return Response(status_code=204)
        await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": row.site_id})
        active = await session.scalar(select(Job.id).where(Job.site_id == row.site_id, Job.status == "running"))
        if active:
            return Response(status_code=204)
        row.status = "running"
        row.started_at = now()
        row.lease_until = now() + timedelta(seconds=90)
        row.attempts += 1
        site = await session.get(Site, row.site_id)
        if row.kind == "provision":
            site.status = "provisioning"
        elif row.kind == "verify":
            site.status = "reviewing"
        elif row.kind == "stop":
            site.status = "stopping"
        elif row.kind == "start":
            site.status = "starting"
        else:
            site.status = "updating" if site.revision else "building"
        site.updated_at = now()
        stage = {"provision": "Préparation de WordPress", "verify": "Vérification du site public", "stop": "Arrêt du site", "start": "Démarrage du site"}.get(row.kind, "Modification en cours")
        session.add(Event(site_id=site.id, kind="stage", text=stage))
        owner = await session.get(User, site.user_id)
        payload = json.loads(row.payload)
        if payload.get("message_id"):
            message = await session.get(Message, payload["message_id"])
            payload["message"] = message.content if message and message.site_id == site.id else ""
        return {"id": row.id, "kind": row.kind, "site": site_json(site), "owner_email": owner.email, "reference_url": site.reference_url, "payload": payload, "thread_id": site.codex_thread_id}


@app.post("/internal/jobs/{job_id}/heartbeat")
async def job_heartbeat(job_id: str, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(Job, job_id)
    if not row or row.status != "running":
        raise HTTPException(409, "Tâche inactive")
    row.lease_until = now() + timedelta(seconds=90)
    await session.commit()
    return {"ok": True}


@app.post("/internal/jobs/result")
async def job_result(data: JobResult, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(Job, data.job_id)
    if not row or row.status != "running":
        raise HTTPException(404, "Tâche introuvable")
    site = await session.get(Site, row.site_id)
    if data.status not in {"done", "failed", "waiting_for_input"}:
        raise HTTPException(422, "État invalide")
    row.status = data.status
    row.finished_at = now()
    row.lease_until = None
    provisioned = row.kind == "provision" and data.status == "done"
    built = row.kind == "build" and data.status == "done"
    if provisioned:
        site.status, default_stage = "building", "WordPress prêt"
    elif built:
        site.status, default_stage = "reviewing", "Vérification HTTPS"
    elif data.status != "done":
        site.status, default_stage = data.status, "Intervention nécessaire"
    elif row.kind == "stop":
        site.status, default_stage = "stopped", "Site arrêté"
    elif row.kind == "start":
        site.status, default_stage = site.resume_status or "published", "Site redémarré"
    else:
        site.status, default_stage = "published", "Site en ligne"
    site.current_stage = data.stage or default_stage
    site.last_error = data.error[:1000] if data.error else None
    site.updated_at = now()
    if data.thread_id:
        site.codex_thread_id = data.thread_id
    if row.kind == "build" and data.status in {"done", "waiting_for_input"}:
        if not data.source_commit or not re.fullmatch(r"[0-9a-f]{40}", data.source_commit):
            raise HTTPException(422, "Commit source manquant")
        site.source_commit = data.source_commit
    if data.status == "done" and row.kind == "build":
        site.revision += 1
    if provisioned:
        session.add(Job(site_id=site.id, kind="build", payload="{}"))
    if built:
        session.add(Job(site_id=site.id, kind="verify", payload="{}"))
    if data.reply:
        session.add(Message(site_id=site.id, role="assistant", content=data.reply[:12000]))
    session.add(Event(site_id=site.id, kind="stage", text=site.current_stage))
    await session.commit()
    return {"ok": True}


@app.post("/internal/sites/{site_id}/event")
async def internal_event(site_id: str, data: dict, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404)
    stage = str(data.get("text", ""))[:160]
    kind = str(data.get("kind", "stage"))
    if kind not in {"stage", "site_changed"}:
        raise HTTPException(422, "Type d'événement invalide")
    if stage:
        site.current_stage = stage
        session.add(Event(site_id=site_id, kind=kind, text=stage))
        await session.commit()
    return {"ok": True}


@app.get("/api/admin/overview")
async def admin_overview(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    return {
        "users": await session.scalar(select(func.count(User.id))),
        "sites": await session.scalar(select(func.count(Site.id))),
        "published": await session.scalar(select(func.count(Site.id)).where(Site.status == "published")),
        "failed": await session.scalar(select(func.count(Site.id)).where(Site.status == "failed")),
        "pending_jobs": await session.scalar(select(func.count(Job.id)).where(Job.status == "pending")),
        "running_jobs": await session.scalar(select(func.count(Job.id)).where(Job.status == "running")),
    }


@app.get("/api/admin/users")
async def admin_users(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)], search: str = "", offset: int = 0):
    query = select(User).order_by(User.created_at.desc()).offset(max(0, offset)).limit(100)
    if search.strip():
        query = query.where(User.email.ilike("%" + search.strip().replace("%", "\\%")[:100] + "%"))
    rows = (await session.scalars(query)).all()
    result = []
    for user in rows:
        count = await session.scalar(select(func.count(Site.id)).where(Site.user_id == user.id))
        result.append({"id": user.id, "email": user.email, "is_admin": user.is_admin, "is_disabled": user.is_disabled, "sites": count, "created_at": user.created_at.isoformat()})
    return result


@app.get("/api/admin/sites")
async def admin_sites(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)], offset: int = 0):
    rows = (await session.execute(select(Site, User.email).join(User, Site.user_id == User.id).order_by(Site.created_at.desc()).offset(max(0, offset)).limit(100))).all()
    return [{**site_json(site), "owner_email": email} for site, email in rows]


@app.patch("/api/admin/users/{user_id}")
async def admin_update_user(user_id: str, data: AdminUserUpdate, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    target = await session.get(User, user_id)
    if not target or target.is_admin:
        raise HTTPException(404, "Client introuvable")
    target.is_disabled = data.disabled
    session.add(AuditEvent(actor_user_id=actor.id, action="client_disabled" if data.disabled else "client_enabled", target_user_id=target.id))
    await session.commit()
    return {"id": target.id, "disabled": target.is_disabled}


@app.get("/api/admin/sites/{site_id}")
async def admin_site_detail(site_id: str, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    owner = await session.get(User, site.user_id)
    jobs = (await session.scalars(select(Job).where(Job.site_id == site.id).order_by(Job.created_at.desc()).limit(50))).all()
    messages = (await session.scalars(select(Message).where(Message.site_id == site.id).order_by(Message.created_at.desc()).limit(50))).all()
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_view_site", target_site_id=site.id, target_user_id=owner.id))
    await session.commit()
    return {"site": site_json(site), "owner_email": owner.email,
            "jobs": [{"id": job.id, "kind": job.kind, "status": job.status, "attempts": job.attempts, "created_at": job.created_at.isoformat()} for job in jobs],
            "messages": [{"role": msg.role, "content": msg.content, "created_at": msg.created_at.isoformat()} for msg in reversed(messages)]}


@app.get("/api/admin/audit")
async def admin_audit(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200))).all()
    return [{"id": item.id, "actor_user_id": item.actor_user_id, "action": item.action, "target_user_id": item.target_user_id, "target_site_id": item.target_site_id, "created_at": item.created_at.isoformat()} for item in rows]


@app.post("/api/admin/users/{user_id}/impersonate")
async def admin_impersonate(user_id: str, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, _, login_session = identity
    if not actor.is_admin:
        raise HTTPException(403, "Administration réservée")
    target = await session.get(User, user_id)
    if not target or target.is_admin:
        raise HTTPException(404, "Client introuvable")
    login_session.impersonated_user_id = target.id
    session.add(AuditEvent(actor_user_id=actor.id, action="impersonate_start", target_user_id=target.id))
    await session.commit()
    return {"id": target.id, "email": target.email, "impersonating": True}


@app.post("/api/admin/impersonation/stop")
async def admin_stop_impersonation(request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, _, login_session = identity
    if not actor.is_admin:
        raise HTTPException(403, "Administration réservée")
    if login_session.impersonated_user_id:
        session.add(AuditEvent(actor_user_id=actor.id, action="impersonate_stop", target_user_id=login_session.impersonated_user_id))
        login_session.impersonated_user_id = None
        await session.commit()
    return {"id": actor.id, "email": actor.email, "impersonating": False}


@app.post("/api/admin/sites/{site_id}/retry")
async def admin_retry_site(site_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    latest = await session.scalar(select(Job).where(Job.site_id == site.id).order_by(Job.created_at.desc()).limit(1))
    if not latest or latest.status != "failed":
        raise HTTPException(409, "Aucune tâche échouée à reprendre")
    latest.status = "pending"
    site.status = {"verify": "reviewing", "provision": "provisioning", "stop": "stopping", "start": "starting"}.get(latest.kind, "building")
    site.last_error = None
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_retry_site", target_site_id=site.id, target_user_id=site.user_id))
    session.add(Event(site_id=site.id, kind="stage", text="Reprise par l'administration"))
    await session.commit()
    return site_json(site)


@app.post("/api/admin/sites/{site_id}/stop")
async def admin_stop_site(site_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    if site.status in {"stopped", "stopping", "starting", "reserved", "provisioning"}:
        raise HTTPException(409, "Le site ne peut pas être arrêté dans cet état")
    active = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])))
    if active:
        raise HTTPException(409, "Une tâche est déjà en cours pour ce site")
    site.resume_status = site.status
    session.add(Job(site_id=site.id, kind="stop"))
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_stop_site", target_site_id=site.id, target_user_id=site.user_id))
    await session.commit()
    return {"queued": True}


@app.post("/api/admin/sites/{site_id}/start")
async def admin_start_site(site_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    if site.status != "stopped":
        raise HTTPException(409, "Ce site n'est pas arrêté")
    active = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])))
    if active:
        raise HTTPException(409, "Une tâche est déjà en cours pour ce site")
    session.add(Job(site_id=site.id, kind="start"))
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_start_site", target_site_id=site.id, target_user_id=site.user_id))
    await session.commit()
    return {"queued": True}
