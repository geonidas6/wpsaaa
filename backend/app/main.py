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
import mimetypes
from urllib.parse import urlsplit
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import httpx

from fastapi import Cookie, Depends, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, delete, select, func, text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from .mailer import send_mail


DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://wpsass:wpsass@db:5432/wpsass")
PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://wpsass.it-sefako.com").rstrip("/")
PROVISIONER_TOKEN = os.environ.get("PROVISIONER_TOKEN", "")
SESSION_DAYS = 30
MAX_TOTAL_SITES = int(os.environ.get("MAX_TOTAL_SITES", "3"))
UPLOAD_DIR = Path(os.environ.get("WPSASS_UPLOAD_DIR", "/app/uploads"))
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_UPLOAD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg",
    ".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".csv", ".xls", ".xlsx", ".ppt", ".pptx"}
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
    full_name: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    password_hash: Mapped[str] = mapped_column(Text)
    is_admin: Mapped[bool] = mapped_column(default=False)
    is_disabled: Mapped[bool] = mapped_column(default=False)
    deletion_pending: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_required: Mapped[bool] = mapped_column(default=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SmtpSettings(Base):
    __tablename__ = "smtp_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(default=False)
    host: Mapped[str | None] = mapped_column(String(253), nullable=True)
    port: Mapped[int] = mapped_column(Integer, default=587)
    tls_mode: Mapped[str] = mapped_column(String(16), default="starttls")
    username: Mapped[str | None] = mapped_column(String(320), nullable=True)
    password_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    sender: Mapped[str | None] = mapped_column(String(320), nullable=True)


class CodexUsage(Base):
    __tablename__ = "codex_usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    windows_json: Mapped[str] = mapped_column(Text, default="[]")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CodexSettings(Base):
    __tablename__ = "codex_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)


class CodexCatalog(Base):
    __tablename__ = "codex_catalog"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    models_json: Mapped[str] = mapped_column(Text, default="[]")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BillingSettings(Base):
    __tablename__ = "billing_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    trial_days: Mapped[int] = mapped_column(Integer, default=7)
    trial_site_limit: Mapped[int] = mapped_column(Integer, default=3)
    global_site_limit: Mapped[int] = mapped_column(Integer, default=3)
    max_backups_per_site: Mapped[int] = mapped_column(Integer, default=7)
    fedapay_environment: Mapped[str] = mapped_column(String(16), default="sandbox")
    fedapay_public_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    fedapay_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(100))
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="XOF")
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    site_limit: Mapped[int] = mapped_column(Integer, default=3)
    enabled: Mapped[bool] = mapped_column(default=False)


class Subscription(Base):
    __tablename__ = "subscriptions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    plan_id: Mapped[str | None] = mapped_column(ForeignKey("plans.id"), nullable=True)
    site_limit: Mapped[int] = mapped_column(Integer)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="active")
    last_payment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"))
    provider_transaction_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    provider_secret_ciphertext: Mapped[str] = mapped_column(Text)
    environment: Mapped[str] = mapped_column(String(16))
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    duration_days: Mapped[int] = mapped_column(Integer)
    site_limit: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="creating")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
    context: Mapped[str] = mapped_column(Text, default="[]")
    attachments_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    filename: Mapped[str] = mapped_column(String(180))
    mime: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class QualityReview(Base):
    __tablename__ = "site_quality_reviews"
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), primary_key=True)
    report_json: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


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


class BackupRecord(Base):
    __tablename__ = "site_backups"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"), index=True)
    filename: Mapped[str] = mapped_column(String(160), unique=True)
    source: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="available")
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class EmailIn(BaseModel):
    email: EmailStr


class ProfileIn(BaseModel):
    full_name: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)
    email: EmailStr
    current_password: str = Field(min_length=1, max_length=256)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class CodexWindowIn(BaseModel):
    kind: str = Field(pattern="^(primary|secondary)$")
    duration_minutes: int | None = Field(default=None, ge=1, le=20160)
    remaining_percent: float = Field(ge=0, le=100)
    resets_at: int | None = Field(default=None, ge=0)


class CodexUsageIn(BaseModel):
    windows: list[CodexWindowIn] = Field(max_length=2)


class CodexCatalogModelIn(BaseModel):
    id: str = Field(max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
    name: str = Field(min_length=1, max_length=100)


class CodexCatalogIn(BaseModel):
    models: list[CodexCatalogModelIn] = Field(min_length=1, max_length=100)


class JobProgressIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class TokenIn(BaseModel):
    token: str = Field(min_length=30, max_length=200)


class ResetPasswordIn(TokenIn):
    password: str = Field(min_length=12, max_length=256)


class SmtpSettingsIn(BaseModel):
    enabled: bool = False
    host: str | None = Field(default=None, max_length=253, pattern=r"^[A-Za-z0-9.-]*$")
    port: int = Field(default=587, ge=1, le=65535)
    tls_mode: str = Field(default="starttls", pattern="^(starttls|ssl)$")
    username: str | None = Field(default=None, max_length=320)
    password: str | None = Field(default=None, max_length=300)
    sender: EmailStr | None = None


class AdminUserUpdate(BaseModel):
    disabled: bool


class BillingSettingsIn(BaseModel):
    trial_days: int = Field(ge=1, le=90)
    trial_site_limit: int = Field(ge=1, le=100)
    global_site_limit: int = Field(ge=1, le=1000)
    max_backups_per_site: int = Field(ge=1, le=100)
    fedapay_environment: str = Field(pattern="^(sandbox|live)$")
    fedapay_public_key: str | None = Field(default=None, max_length=200)
    fedapay_secret_key: str | None = Field(default=None, max_length=300)


class BackupRegisterIn(BaseModel):
    site_id: str
    filename: str = Field(max_length=160)
    source: str = Field(pattern="^(manual|scheduled|safety|pre_ai|imported)$")
    size_bytes: int = Field(ge=1)
    preserve_existing: bool = False


class PlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    amount: int = Field(ge=1, le=100000000)
    currency: str = Field(default="XOF", pattern="^[A-Z]{3}$")
    duration_days: int = Field(ge=1, le=366)
    site_limit: int = Field(ge=1, le=100)
    enabled: bool = False


class CheckoutIn(BaseModel):
    plan_id: str


class AdminSubscriptionGrantIn(BaseModel):
    plan_id: str | None = None
    days: int = Field(ge=1, le=366)
    site_limit: int = Field(default=3, ge=1, le=100)


class CodexModelIn(BaseModel):
    model: str | None = Field(default=None, max_length=80)


class AdminTrialIn(BaseModel):
    days_from_now: int = Field(ge=0, le=90)


class SiteIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=1, max_length=12000)
    language: str = Field(default="fr_FR", max_length=16)
    reference_url: str | None = Field(default=None, max_length=2048)


class PreviewSelection(BaseModel):
    page: str = Field(max_length=2048)
    selector: str = Field(max_length=500)
    elementor_id: str = Field(default="", max_length=80)
    tag: str = Field(default="", max_length=32)
    text: str = Field(default="", max_length=180)
    instruction: str = Field(min_length=1, max_length=1500)


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=12000)
    targets: list[PreviewSelection] = Field(default_factory=list, max_length=5)
    attachments: list[str] = Field(default_factory=list, max_length=5)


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


def encrypt_billing_secret(label: str, value: str) -> str:
    key = hashlib.sha256((PROVISIONER_TOKEN + ":billing").encode()).digest()
    nonce = secrets.token_bytes(12)
    return base64.urlsafe_b64encode(nonce + AESGCM(key).encrypt(nonce, value.encode(), label.encode())).decode()


def decrypt_billing_secret(label: str, value: str | None) -> str | None:
    if not value:
        return None
    key = hashlib.sha256((PROVISIONER_TOKEN + ":billing").encode()).digest()
    raw = base64.urlsafe_b64decode(value)
    return AESGCM(key).decrypt(raw[:12], raw[12:], label.encode()).decode()


def plan_json(plan: Plan) -> dict:
    return {"id": plan.id, "name": plan.name, "amount": plan.amount, "currency": plan.currency,
            "duration_days": plan.duration_days, "site_limit": plan.site_limit, "enabled": plan.enabled}


async def settings_row(session: AsyncSession) -> BillingSettings:
    row = await session.get(BillingSettings, 1)
    if not row:
        row = BillingSettings(id=1, trial_days=7, trial_site_limit=3, global_site_limit=MAX_TOTAL_SITES, max_backups_per_site=7, fedapay_environment="sandbox")
        session.add(row)
        await session.flush()
    return row


async def smtp_settings_row(session: AsyncSession) -> SmtpSettings:
    row = await session.get(SmtpSettings, 1)
    if not row:
        row = SmtpSettings(id=1, enabled=False, port=587, tls_mode="starttls")
        session.add(row)
        await session.flush()
    return row


def smtp_ready(settings: SmtpSettings) -> bool:
    return bool(settings.enabled and settings.host and settings.sender and (not settings.username or settings.password_ciphertext))


async def issue_auth_email(user: User, purpose: str, session: AsyncSession) -> bool:
    settings = await smtp_settings_row(session)
    if not smtp_ready(settings):
        raise HTTPException(503, "L'envoi d'e-mails n'est pas encore configuré")
    recent = await session.scalar(select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose).order_by(AuthToken.created_at.desc()).limit(1))
    if recent and recent.used_at is None and recent.created_at > now() - timedelta(minutes=2):
        return False
    previous = (await session.scalars(select(AuthToken).where(AuthToken.user_id == user.id,
        AuthToken.purpose == purpose, AuthToken.used_at.is_(None)))).all()
    for token in previous:
        token.used_at = now()
    raw = secrets.token_urlsafe(48)
    record = AuthToken(user_id=user.id, purpose=purpose, token_hash=token_hash(raw),
        expires_at=now() + timedelta(hours=1 if purpose == "verify" else 0, minutes=30 if purpose == "reset" else 0))
    session.add(record)
    await session.commit()
    link = f"{PUBLIC_URL}/#{purpose}={raw}"
    subject = "Vérifiez votre adresse Wpsass" if purpose == "verify" else "Réinitialisez votre mot de passe Wpsass"
    body = ("Ouvrez ce lien pour vérifier votre adresse :\n" if purpose == "verify" else "Ouvrez ce lien pour choisir un nouveau mot de passe :\n") + link + "\n\nCe lien expire bientôt et ne peut servir qu'une fois."
    password = decrypt_billing_secret("smtp_password", settings.password_ciphertext)
    try:
        await asyncio.to_thread(send_mail, host=settings.host, port=settings.port, tls_mode=settings.tls_mode,
            username=settings.username, password=password, sender=settings.sender, recipient=user.email,
            subject=subject, body=body)
    except Exception as exc:
        record.used_at = now()
        await session.commit()
        raise HTTPException(502, "L'e-mail n'a pas pu être envoyé. Réessayez plus tard") from exc
    return True


async def entitlement(user: User, session: AsyncSession) -> dict:
    settings = await settings_row(session)
    subscription = await session.get(Subscription, user.id)
    subscribed = bool(subscription and subscription.status == "active" and subscription.current_period_end > now())
    trial_active = bool(user.trial_ends_at and user.trial_ends_at > now())
    return {"active": user.is_admin or trial_active or subscribed,
            "trial_ends_at": user.trial_ends_at.isoformat() if user.trial_ends_at else None,
            "trial_active": trial_active, "subscribed": subscribed,
            "subscription_ends_at": subscription.current_period_end.isoformat() if subscription else None,
            "site_limit": subscription.site_limit if subscribed else settings.trial_site_limit}


def fedapay_api_base(environment: str) -> str:
    return "https://api.fedapay.com/v1" if environment == "live" else "https://sandbox-api.fedapay.com/v1"


async def fedapay_request(environment: str, secret: str, method: str, path: str, payload: dict | None = None) -> dict:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.request(method, fedapay_api_base(environment) + path,
                headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}, json=payload)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("Invalid FedaPay response")
            return result
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "FedaPay est momentanément indisponible") from exc


def fedapay_transaction(data: dict) -> dict:
    # The API reference returns a transaction object; older SDKs wrap it.
    for key in ("transaction", "v1/transaction"):
        if isinstance(data.get(key), dict):
            return data[key]
    return data


def payment_json(payment: Payment) -> dict:
    return {"id": payment.id, "plan_id": payment.plan_id, "amount": payment.amount,
            "currency": payment.currency, "status": payment.status,
            "created_at": payment.created_at.isoformat(),
            "paid_at": payment.paid_at.isoformat() if payment.paid_at else None}


def backup_json(item: BackupRecord) -> dict:
    return {"id": item.id, "source": item.source, "status": item.status,
            "size_bytes": item.size_bytes, "created_at": item.created_at.isoformat()}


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
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS deletion_pending boolean NOT NULL DEFAULT false"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS trial_ends_at timestamptz"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS verification_required boolean NOT NULL DEFAULT false"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at timestamptz"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS full_name varchar(160) NOT NULL DEFAULT ''"))
        await conn.execute(sql_text("ALTER TABLE users ADD COLUMN IF NOT EXISTS phone varchar(40) NOT NULL DEFAULT ''"))
        await conn.execute(sql_text("UPDATE users SET trial_ends_at = now() + interval '7 days' WHERE trial_ends_at IS NULL AND is_admin = false"))
        await conn.execute(sql_text("ALTER TABLE billing_settings ADD COLUMN IF NOT EXISTS global_site_limit integer NOT NULL DEFAULT 3"))
        await conn.execute(sql_text("ALTER TABLE billing_settings ADD COLUMN IF NOT EXISTS max_backups_per_site integer NOT NULL DEFAULT 7"))
        await conn.execute(sql_text("INSERT INTO billing_settings (id, trial_days, trial_site_limit, global_site_limit, max_backups_per_site, fedapay_environment) VALUES (1, 7, 3, :limit, 7, 'sandbox') ON CONFLICT (id) DO NOTHING"), {"limit": MAX_TOTAL_SITES})
        await conn.execute(sql_text("ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS last_payment_id varchar(36)"))
        await conn.execute(sql_text("ALTER TABLE subscriptions ALTER COLUMN plan_id DROP NOT NULL"))
        await conn.execute(sql_text("INSERT INTO smtp_settings (id, enabled, port, tls_mode) VALUES (1, false, 587, 'starttls') ON CONFLICT (id) DO NOTHING"))
        await conn.execute(sql_text("ALTER TABLE login_sessions ADD COLUMN IF NOT EXISTS impersonated_user_id varchar(36)"))
        await conn.execute(sql_text("ALTER TABLE messages ADD COLUMN IF NOT EXISTS context text NOT NULL DEFAULT '[]'"))
        await conn.execute(sql_text("ALTER TABLE messages ADD COLUMN IF NOT EXISTS attachments_json text NOT NULL DEFAULT '[]'"))
        await conn.execute(sql_text("UPDATE jobs SET lease_until = now() - interval '1 second' WHERE status = 'running' AND lease_until IS NULL"))
    yield
    await engine.dispose()


app = FastAPI(title="Wpsass", lifespan=lifespan)
static_path = Path(__file__).parent.parent / "static"
mimetypes.add_type("image/webp", ".webp")
app.mount("/static", StaticFiles(directory=static_path), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method == "POST" and re.fullmatch(r"/api/sites/[^/]+/uploads", request.url.path):
        declared_size = request.headers.get("content-length", "")
        if declared_size.isdecimal() and int(declared_size) > MAX_UPLOAD_BYTES + 1024 * 1024:
            return Response(content=json.dumps({"detail": "Fichier trop volumineux (20 Mo maximum)"}), status_code=413, media_type="application/json")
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
    site = await session.scalar(select(Site).where(Site.id == site_id, Site.user_id == user.id, Site.status != "deleted"))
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
    asset_hash = hashlib.sha256(b"".join((static_path / name).read_bytes() for name in ("app.css", "landing.css", "app.js"))).hexdigest()[:12]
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
    settings = await settings_row(session)
    smtp = await smtp_settings_row(session)
    user = User(email=email, password_hash=hash_password(data.password), trial_ends_at=now() + timedelta(days=settings.trial_days), verification_required=smtp_ready(smtp))
    session.add(user)
    await session.flush()
    token = secrets.token_urlsafe(48)
    session.add(LoginSession(user_id=user.id, token_hash=token_hash(token), expires_at=now() + timedelta(days=SESSION_DAYS)))
    await session.commit()
    set_login_cookie(response, token)
    sent = False
    if user.verification_required:
        try:
            sent = await issue_auth_email(user, "verify", session)
        except HTTPException:
            pass  # The account and trial still exist; the user can request a new link.
    return {"id": user.id, "email": user.email, "verification_sent": sent}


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


@app.get("/api/auth/capabilities")
async def auth_capabilities(session: Annotated[AsyncSession, Depends(db)]):
    return {"email_delivery": smtp_ready(await smtp_settings_row(session))}


@app.post("/api/auth/verification/request")
async def request_verification(request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    if user.email_verified_at:
        return {"ok": True}
    sent = await issue_auth_email(user, "verify", session)
    return {"ok": True, "sent": sent}


@app.post("/api/auth/verify")
async def verify_email(data: TokenIn, request: Request, session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    row = await session.scalar(select(AuthToken).where(AuthToken.token_hash == token_hash(data.token), AuthToken.purpose == "verify").with_for_update())
    if not row or row.used_at or row.expires_at <= now():
        raise HTTPException(400, "Lien de vérification invalide ou expiré")
    user = await session.get(User, row.user_id)
    if not user:
        raise HTTPException(400, "Lien de vérification invalide")
    user.email_verified_at = now()
    row.used_at = now()
    await session.commit()
    return {"ok": True}


@app.post("/api/auth/recovery")
async def request_recovery(data: EmailIn, request: Request, session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    if not smtp_ready(await smtp_settings_row(session)):
        raise HTTPException(503, "La récupération par e-mail n'est pas encore configurée")
    user = await session.scalar(select(User).where(User.email == data.email.lower().strip(), User.is_disabled == False))  # noqa: E712
    if user:
        try:
            await issue_auth_email(user, "reset", session)
        except HTTPException:
            pass  # Keep the same response for known and unknown addresses.
    return {"ok": True}


@app.post("/api/auth/reset")
async def reset_password(data: ResetPasswordIn, request: Request, session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    row = await session.scalar(select(AuthToken).where(AuthToken.token_hash == token_hash(data.token), AuthToken.purpose == "reset").with_for_update())
    if not row or row.used_at or row.expires_at <= now():
        raise HTTPException(400, "Lien de récupération invalide ou expiré")
    user = await session.get(User, row.user_id)
    if not user or user.is_disabled:
        raise HTTPException(400, "Lien de récupération invalide")
    user.password_hash = hash_password(data.password)
    row.used_at = now()
    await session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    await session.commit()
    return {"ok": True}


@app.get("/api/me")
async def me(identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    actor, user, login_session = identity
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "phone": user.phone, "is_admin": actor.is_admin, "impersonating": bool(login_session.impersonated_user_id), "actor_email": actor.email if login_session.impersonated_user_id else None, "billing": await entitlement(user, session), "verification_required": user.verification_required, "email_verified": bool(user.email_verified_at)}


@app.put("/api/me/profile")
async def update_profile(data: ProfileIn, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, user, login_session = identity
    if login_session.impersonated_user_id:
        raise HTTPException(403, "Quittez l'impersonation pour modifier votre profil")
    if not valid_password(data.current_password, actor.password_hash):
        raise HTTPException(401, "Mot de passe actuel incorrect")
    email = data.email.lower().strip()
    if email != actor.email and await session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Cette adresse e-mail est déjà utilisée")
    actor.full_name = data.full_name.strip()
    actor.phone = data.phone.strip()
    email_changed = email != actor.email
    if email_changed:
        actor.email = email
        smtp = await smtp_settings_row(session)
        actor.verification_required = smtp_ready(smtp)
        actor.email_verified_at = None
        await session.execute(delete(AuthToken).where(AuthToken.user_id == actor.id, AuthToken.purpose == "verify"))
    session.add(AuditEvent(actor_user_id=actor.id, action="profile_updated", target_user_id=actor.id))
    await session.commit()
    verification_sent = False
    if email_changed and actor.verification_required:
        try:
            verification_sent = await issue_auth_email(actor, "verify", session)
        except HTTPException:
            pass
    return {"ok": True, "email_changed": email_changed, "verification_sent": verification_sent}


@app.put("/api/me/password")
async def change_password(data: PasswordChangeIn, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, _, login_session = identity
    if login_session.impersonated_user_id:
        raise HTTPException(403, "Quittez l'impersonation pour modifier votre mot de passe")
    if not valid_password(data.current_password, actor.password_hash):
        raise HTTPException(401, "Mot de passe actuel incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(422, "Choisissez un nouveau mot de passe différent")
    actor.password_hash = hash_password(data.new_password)
    await session.execute(delete(LoginSession).where(LoginSession.user_id == actor.id, LoginSession.id != login_session.id))
    session.add(AuditEvent(actor_user_id=actor.id, action="password_changed", target_user_id=actor.id))
    await session.commit()
    return {"ok": True}


@app.get("/api/billing")
async def billing_summary(user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    settings = await settings_row(session)
    plans = (await session.scalars(select(Plan).where(Plan.enabled == True).order_by(Plan.amount))).all()  # noqa: E712
    payments = (await session.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(50))).all()
    return {"entitlement": await entitlement(user, session), "plans": [plan_json(p) for p in plans],
            "payments": [payment_json(p) for p in payments],
            "checkout_ready": bool(settings.fedapay_public_key and settings.fedapay_secret_ciphertext),
            "environment": settings.fedapay_environment}


@app.post("/api/billing/checkout")
async def billing_checkout(data: CheckoutIn, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    settings = await settings_row(session)
    plan = await session.get(Plan, data.plan_id)
    if not plan or not plan.enabled:
        raise HTTPException(404, "Offre introuvable")
    secret = decrypt_billing_secret("fedapay_secret", settings.fedapay_secret_ciphertext)
    if not secret or not settings.fedapay_public_key:
        raise HTTPException(503, "Le paiement n'est pas encore configuré")
    payment_id = uid()
    payment = Payment(id=payment_id, user_id=user.id, plan_id=plan.id,
        provider_secret_ciphertext=encrypt_billing_secret(f"payment:{payment_id}", secret),
        environment=settings.fedapay_environment, amount=plan.amount, currency=plan.currency,
        duration_days=plan.duration_days, site_limit=plan.site_limit)
    session.add(payment)
    await session.commit()
    try:
        data_out = fedapay_transaction(await fedapay_request(settings.fedapay_environment, secret, "POST", "/transactions", {
            "description": f"Abonnement Wpsass {plan.name}", "amount": plan.amount,
            "currency": {"iso": plan.currency}, "callback_url": f"{PUBLIC_URL}/?billing=return",
            "custom_metadata": {"wpsass_payment_id": payment.id}, "customer": {"email": user.email},
        }))
        transaction_id = data_out.get("id")
        if not str(transaction_id).isdigit():
            raise HTTPException(502, "Réponse de paiement invalide")
        payment.provider_transaction_id = str(transaction_id)
        payment.status = "pending"
        await session.commit()
        return {"payment_id": payment.id, "transaction_id": int(transaction_id),
                "public_key": settings.fedapay_public_key, "environment": settings.fedapay_environment}
    except Exception:
        payment.status = "failed"
        await session.commit()
        raise


async def reconcile_payment(payment: Payment, session: AsyncSession) -> dict:
    if not payment.provider_transaction_id:
        raise HTTPException(409, "Transaction en cours de création")
    secret = decrypt_billing_secret(f"payment:{payment.id}", payment.provider_secret_ciphertext)
    transaction = fedapay_transaction(await fedapay_request(payment.environment, secret, "GET", f"/transactions/{payment.provider_transaction_id}"))
    if str(transaction.get("id")) != payment.provider_transaction_id or transaction.get("amount") != payment.amount:
        raise HTTPException(502, "La transaction FedaPay ne correspond pas à la commande")
    currency = transaction.get("currency")
    if isinstance(currency, dict) and currency.get("iso") and currency["iso"] != payment.currency:
        raise HTTPException(502, "La devise FedaPay ne correspond pas à la commande")
    metadata = transaction.get("custom_metadata")
    if isinstance(metadata, dict) and metadata.get("wpsass_payment_id") and metadata["wpsass_payment_id"] != payment.id:
        raise HTTPException(502, "La référence FedaPay ne correspond pas à la commande")
    provider_status = str(transaction.get("status", ""))
    # Lock after the network request: webhook retries and browser checks can arrive together.
    row = await session.scalar(select(Payment).where(Payment.id == payment.id).with_for_update())
    if provider_status in {"approved", "transferred"} and row.environment == "sandbox":
        row.status = "test_paid"
    elif provider_status in {"approved", "transferred"} and row.status not in {"paid", "refunded"}:
        owner = await session.get(User, row.user_id)
        subscription = await session.get(Subscription, row.user_id, with_for_update=True)
        start = max(now(), owner.trial_ends_at or now(), subscription.current_period_end if subscription and subscription.status == "active" else now())
        if not subscription:
            subscription = Subscription(user_id=row.user_id, plan_id=row.plan_id, site_limit=row.site_limit,
                current_period_end=start + timedelta(days=row.duration_days), status="active", last_payment_id=row.id)
            session.add(subscription)
        else:
            subscription.plan_id = row.plan_id
            subscription.site_limit = row.site_limit
            subscription.current_period_end = start + timedelta(days=row.duration_days)
            subscription.status = "active"
            subscription.last_payment_id = row.id
        row.status = "paid"
        row.paid_at = now()
        session.add(AuditEvent(actor_user_id=row.user_id, action="subscription_payment_verified", target_user_id=row.user_id))
    elif provider_status == "refunded" and row.status == "test_paid":
        row.status = "refunded"
    elif provider_status == "refunded" and row.status == "paid":
        row.status = "refunded"
        subscription = await session.get(Subscription, row.user_id, with_for_update=True)
        if subscription and subscription.last_payment_id == row.id:
            subscription.status = "canceled"
        session.add(AuditEvent(actor_user_id=row.user_id, action="subscription_payment_refunded", target_user_id=row.user_id))
    elif row.status not in {"paid", "refunded"} and provider_status in {"pending", "declined", "canceled", "expired"}:
        row.status = provider_status
    await session.commit()
    return {"payment": payment_json(row), "provider_status": provider_status}


@app.post("/api/billing/payments/{payment_id}/verify")
async def billing_verify(payment_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    payment = await session.scalar(select(Payment).where(Payment.id == payment_id, Payment.user_id == user.id))
    if not payment:
        raise HTTPException(404, "Paiement introuvable")
    return await reconcile_payment(payment, session)


@app.post("/api/billing/fedapay/webhook")
async def fedapay_webhook(request: Request, session: Annotated[AsyncSession, Depends(db)], x_wpsass_webhook_key: str | None = Header(default=None)):
    settings = await settings_row(session)
    expected = decrypt_billing_secret("webhook_token", settings.webhook_token_ciphertext)
    if not expected or not x_wpsass_webhook_key or not hmac.compare_digest(expected, x_wpsass_webhook_key):
        raise HTTPException(403, "Webhook refusé")
    try:
        event = await request.json()
        transaction_id = str(event.get("object", {}).get("id", ""))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(400, "Événement invalide") from None
    if not transaction_id.isdigit():
        raise HTTPException(400, "Transaction invalide")
    payment = await session.scalar(select(Payment).where(Payment.provider_transaction_id == transaction_id))
    if payment:
        await reconcile_payment(payment, session)
    return {"received": True}


@app.get("/api/sites")
async def list_sites(user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    rows = (await session.scalars(select(Site).where(Site.user_id == user.id, Site.status != "deleted").order_by(Site.created_at.desc()))).all()
    return [site_json(x) for x in rows]


@app.post("/api/sites", status_code=201)
async def create_site(data: SiteIn, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)], idempotency_key: str | None = Header(default=None)):
    check_origin(request)
    if len(data.name.strip()) < 2:
        raise HTTPException(422, "Saisissez un nom de site d'au moins deux caractères")
    if not data.description.strip():
        raise HTTPException(422, "Décrivez votre site en quelques mots")
    if idempotency_key and (len(idempotency_key) > 100 or not re.fullmatch(r"[A-Za-z0-9._-]+", idempotency_key)):
        raise HTTPException(422, "Identifiant de requête invalide")
    # A customer often puts the existing site's URL in the brief instead of the optional URL field.
    mentioned_url = re.search(r"https://[^\s<>\"']+", data.description, re.IGNORECASE)
    reference_input = data.reference_url
    if not reference_input and mentioned_url:
        reference_input = mentioned_url.group(0).rstrip(".,;:!?)")
    reference = await checked_reference_url(reference_input)
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(791245)"))
    if idempotency_key:
        existing = await session.scalar(select(Site).where(Site.user_id == user.id, Site.request_key == idempotency_key))
        if existing:
            return site_json(existing)
    access = await entitlement(user, session)
    if user.verification_required and not user.email_verified_at:
        raise HTTPException(403, "Vérifiez votre adresse e-mail avant de créer un site")
    if not access["active"]:
        raise HTTPException(402, "Votre essai est terminé. Choisissez un abonnement pour créer un site")
    if (await session.scalar(select(func.count(Site.id)).where(Site.status != "deleted"))) >= (await settings_row(session)).global_site_limit:
        raise HTTPException(503, "La capacité de création est momentanément atteinte")
    if (await session.scalar(select(func.count(Site.id)).where(Site.user_id == user.id, Site.status != "deleted"))) >= access["site_limit"]:
        raise HTTPException(429, "Limite de sites de votre offre atteinte")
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
    site = await owned_site(site_id, user, session)
    result = site_json(site)
    active = await session.scalar(select(Job).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])).order_by(Job.created_at).limit(1))
    result["active_job"] = {"kind": active.kind, "status": active.status} if active else None
    return result


@app.get("/api/sites/{site_id}/quality")
async def get_site_quality(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    await owned_site(site_id, user, session)
    row = await session.get(QualityReview, site_id)
    return {"checked_at": row.checked_at.isoformat(), **json.loads(row.report_json)} if row else None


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
    site.status = "failed" if latest.kind in {"backup", "restore", "delete_backup", "delete_site"} else "reserved" if latest.kind == "provision" else "building"
    site.last_error = None
    session.add(Event(site_id=site.id, kind="stage", text="Reprise du travail"))
    await session.commit()
    return site_json(site)


@app.post("/api/sites/{site_id}/wp-admin-ticket")
async def wp_admin_ticket(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if site.status in {"reserved", "provisioning", "stopped", "stopping", "starting", "restoring", "deleting_site"}:
        raise HTTPException(409, "WordPress n'est pas disponible pour le moment")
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
    if site.status in {"reserved", "provisioning", "restoring", "deleting_site"}:
        raise HTTPException(409, "L'aperçu est encore en préparation")
    data = {"type": "preview_ticket", "site": site.id, "exp": int(now().timestamp()) + 60, "nonce": secrets.token_urlsafe(18)}
    payload = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(preview_secret(site.id).encode(), payload.encode(), hashlib.sha256).hexdigest()
    return {"url": f"https://{site.slug}.it-sefako.com/?wpsass_preview={payload}.{signature}"}


@app.get("/api/sites/{site_id}/messages")
async def messages(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    await owned_site(site_id, user, session)
    rows = list(reversed((await session.scalars(select(Message).where(Message.site_id == site_id).order_by(Message.created_at.desc(), Message.id.desc()).limit(200))).all()))
    ids = {aid for row in rows for aid in json.loads(row.attachments_json or "[]")}
    files = {item.id: item for item in (await session.scalars(select(Attachment).where(Attachment.site_id == site_id, Attachment.id.in_(ids)))).all()} if ids else {}
    return [{"id": x.id, "role": x.role, "content": x.content, "targets": json.loads(x.context or "[]"),
             "attachments": [{"id": aid, "name": files[aid].filename, "size": files[aid].size_bytes, "mime": files[aid].mime} for aid in json.loads(x.attachments_json or "[]") if aid in files],
             "created_at": x.created_at.isoformat()} for x in rows]


@app.post("/api/sites/{site_id}/uploads", status_code=201)
async def upload_site_file(site_id: str, request: Request, file: Annotated[UploadFile, File()], user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    await owned_site(site_id, user, session)
    if user.verification_required and not user.email_verified_at:
        raise HTTPException(403, "Vérifiez votre adresse e-mail pour continuer")
    if not (await entitlement(user, session))["active"]:
        raise HTTPException(402, "Votre essai est terminé. Choisissez un abonnement pour envoyer des fichiers")
    raw_name = (file.filename or "").replace("\\", "/").split("/")[-1]
    suffix = Path(raw_name).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(415, "Format non accepté. Utilisez une image, un PDF, un document Word, un tableur ou un fichier texte")
    filename = re.sub(r"[\x00-\x1f\x7f]", "", raw_name).strip()[:180]
    if not filename:
        raise HTTPException(422, "Nom de fichier invalide")
    count, total = (await session.execute(select(func.count(Attachment.id), func.coalesce(func.sum(Attachment.size_bytes), 0)).where(Attachment.site_id == site_id))).one()
    if count >= 100 or total >= 250 * 1024 * 1024:
        raise HTTPException(413, "Espace de fichiers atteint pour ce site")
    attachment_id = uid()
    destination = UPLOAD_DIR / attachment_id
    size = 0
    digest = hashlib.sha256()
    try:
        with destination.open("xb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES or total + size > 250 * 1024 * 1024:
                    raise HTTPException(413, "Fichier trop volumineux (20 Mo maximum)")
                output.write(chunk)
                digest.update(chunk)
        if not size:
            raise HTTPException(422, "Le fichier est vide")
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        session.add(Attachment(id=attachment_id, site_id=site_id, filename=filename, mime=mime, size_bytes=size, sha256=digest.hexdigest()))
        await session.commit()
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return {"id": attachment_id, "name": filename, "mime": mime, "size": size}


@app.post("/api/sites/{site_id}/messages")
async def add_message(site_id: str, data: MessageIn, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if any(not target.page.startswith("/") or target.page.startswith("//") or not target.selector.strip()
           or target.instruction.isspace() for target in data.targets):
        raise HTTPException(422, "Sélection de page invalide")
    if user.verification_required and not user.email_verified_at:
        raise HTTPException(403, "Vérifiez votre adresse e-mail pour continuer")
    if not (await entitlement(user, session))["active"]:
        raise HTTPException(402, "Votre essai est terminé. Choisissez un abonnement pour modifier ce site")
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    queued = await session.scalar(select(func.count(Job.id)).where(Job.site_id == site.id, Job.kind == "build", Job.status == "pending"))
    if queued >= 10:
        raise HTTPException(429, "Trop de demandes en attente pour ce site")
    if len(set(data.attachments)) != len(data.attachments):
        raise HTTPException(422, "Un fichier est joint plusieurs fois")
    attachments = (await session.scalars(select(Attachment).where(Attachment.site_id == site.id, Attachment.id.in_(data.attachments)))).all() if data.attachments else []
    if len(attachments) != len(data.attachments):
        raise HTTPException(422, "Un fichier joint n'appartient pas à ce site")
    msg = Message(id=uid(), site_id=site.id, role="user", content=data.content.strip(),
                  context=json.dumps([target.model_dump() for target in data.targets], ensure_ascii=False),
                  attachments_json=json.dumps(data.attachments))
    session.add(msg)
    session.add(Job(site_id=site.id, kind="build", payload=json.dumps({"message_id": msg.id})))
    session.add(Event(site_id=site.id, kind="message", text="Demande reçue"))
    await session.commit()
    return {"id": msg.id, "status": "queued"}


async def require_idle_site(site: Site, session: AsyncSession) -> None:
    if site.status not in {"published", "waiting_for_input", "failed"}:
        raise HTTPException(409, "Attendez la fin du travail en cours sur ce site")
    active = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])))
    if active:
        raise HTTPException(409, "Une opération est déjà en cours sur ce site")


async def purge_user_data(user: User, session: AsyncSession) -> None:
    """Remove local account data after its last tenant has been destroyed."""
    remaining = await session.scalar(select(Site.id).where(Site.user_id == user.id).limit(1))
    if remaining:
        raise RuntimeError("Des sites existent encore pour ce client")
    await session.execute(delete(LoginSession).where((LoginSession.user_id == user.id) | (LoginSession.impersonated_user_id == user.id)))
    await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
    await session.execute(delete(Subscription).where(Subscription.user_id == user.id))
    await session.execute(delete(Payment).where(Payment.user_id == user.id))
    await session.execute(delete(AuditEvent).where((AuditEvent.actor_user_id == user.id) | (AuditEvent.target_user_id == user.id)))
    guard_key = hmac.new(PROVISIONER_TOKEN.encode(), user.email.encode(), hashlib.sha256).hexdigest()
    await session.execute(delete(LoginGuard).where(LoginGuard.key == guard_key))
    await session.delete(user)


async def purge_site_data(site: Site, session: AsyncSession) -> None:
    attachments = (await session.scalars(select(Attachment).where(Attachment.site_id == site.id))).all()
    for item in attachments:
        (UPLOAD_DIR / item.id).unlink(missing_ok=True)
    await session.execute(delete(Attachment).where(Attachment.site_id == site.id))
    await session.execute(delete(BackupRecord).where(BackupRecord.site_id == site.id))
    await session.execute(delete(QualityReview).where(QualityReview.site_id == site.id))
    await session.execute(delete(Message).where(Message.site_id == site.id))
    await session.execute(delete(Event).where(Event.site_id == site.id))
    await session.execute(delete(AuditEvent).where(AuditEvent.target_site_id == site.id))
    await session.execute(delete(Job).where(Job.site_id == site.id))
    await session.delete(site)
    await session.flush()


@app.delete("/api/sites/{site_id}", status_code=202)
async def delete_site(site_id: str, data: dict, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, user, _ = identity
    site = await owned_site(site_id, user, session)
    if data.get("confirm_name") != site.name:
        raise HTTPException(422, "Saisissez exactement le nom du site pour confirmer sa suppression")
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    await session.refresh(site)
    if site.status not in {"reserved", "published", "waiting_for_input", "failed", "stopped"}:
        raise HTTPException(409, "Attendez la fin du travail en cours sur ce site")
    active = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])))
    if active:
        raise HTTPException(409, "Une opération est déjà en cours sur ce site")
    site.status = "deleting_site"
    site.current_stage = "Suppression du site demandée"
    session.add(Job(site_id=site.id, kind="delete_site"))
    session.add(Event(site_id=site.id, kind="stage", text=site.current_stage))
    session.add(AuditEvent(actor_user_id=actor.id, action="site_deletion_requested", target_user_id=user.id, target_site_id=site.id))
    await session.commit()
    return {"queued": True}


@app.get("/api/sites/{site_id}/backups")
async def list_site_backups(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    await owned_site(site_id, user, session)
    rows = (await session.scalars(select(BackupRecord).where(BackupRecord.site_id == site_id, BackupRecord.status == "available").order_by(BackupRecord.created_at.desc()).limit(100))).all()
    active = await session.scalar(select(Job).where(Job.site_id == site_id, Job.kind.in_(["backup", "restore", "delete_backup", "delete_site"]), Job.status.in_(["pending", "running"])).order_by(Job.created_at.desc()).limit(1))
    return {"backups": [backup_json(row) for row in rows], "active_operation": {"kind": active.kind, "status": active.status} if active else None}


@app.post("/api/sites/{site_id}/backups", status_code=202)
async def create_site_backup(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    await session.refresh(site)
    await require_idle_site(site, session)
    session.add(Job(site_id=site.id, kind="backup", payload=json.dumps({"source": "manual"})))
    session.add(Event(site_id=site.id, kind="stage", text="Sauvegarde demandée"))
    await session.commit()
    return {"queued": True}


@app.post("/api/sites/{site_id}/backups/{backup_id}/restore", status_code=202)
async def restore_site_backup(site_id: str, backup_id: str, data: dict, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    if data.get("confirm_name") != site.name:
        raise HTTPException(422, "Saisissez exactement le nom du site pour confirmer la restauration")
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    await session.refresh(site)
    await require_idle_site(site, session)
    backup = await session.scalar(select(BackupRecord).where(BackupRecord.id == backup_id, BackupRecord.site_id == site.id, BackupRecord.status == "available"))
    if not backup:
        raise HTTPException(404, "Sauvegarde introuvable")
    session.add(Job(site_id=site.id, kind="restore", payload=json.dumps({"backup_id": backup.id})))
    session.add(Event(site_id=site.id, kind="stage", text="Restauration demandée"))
    await session.commit()
    return {"queued": True}


@app.delete("/api/sites/{site_id}/backups/{backup_id}", status_code=202)
async def delete_site_backup(site_id: str, backup_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    site = await owned_site(site_id, user, session)
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    await session.refresh(site)
    if site.status not in {"published", "waiting_for_input", "failed", "stopped"}:
        raise HTTPException(409, "Attendez la fin du travail en cours sur ce site")
    active = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.status.in_(["pending", "running"])))
    if active:
        raise HTTPException(409, "Une opération est déjà en cours sur ce site")
    backup = await session.scalar(select(BackupRecord).where(BackupRecord.id == backup_id, BackupRecord.site_id == site.id, BackupRecord.status == "available"))
    if not backup:
        raise HTTPException(404, "Sauvegarde introuvable")
    backup.status = "deleting"
    session.add(Job(site_id=site.id, kind="delete_backup", payload=json.dumps({"backup_id": backup.id})))
    await session.commit()
    return {"queued": True}


@app.get("/api/sites/{site_id}/history")
async def site_history(site_id: str, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)]):
    await owned_site(site_id, user, session)
    rows = (await session.scalars(select(Job).where(Job.site_id == site_id).order_by(Job.created_at.desc()).limit(100))).all()
    return [{"kind": row.kind, "status": row.status, "created_at": row.created_at.isoformat(),
             "finished_at": row.finished_at.isoformat() if row.finished_at else None} for row in rows]


@app.get("/api/sites/{site_id}/events")
async def events(site_id: str, request: Request, user: Annotated[User, Depends(current_user)], session: Annotated[AsyncSession, Depends(db)], last_event_id: int = 0, last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID")):
    await owned_site(site_id, user, session)
    if last_event_id_header is not None:
        try:
            last_event_id = max(last_event_id, int(last_event_id_header))
        except ValueError:
            raise HTTPException(422, "Identifiant d'événement invalide") from None
    elif "last_event_id" not in request.query_params:
        # A fresh studio starts from its current site state; only reconnections replay missed events.
        last_event_id = await session.scalar(select(func.max(Event.id)).where(Event.site_id == site_id)) or 0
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


@app.get("/internal/uploads/{attachment_id}")
async def internal_upload(attachment_id: str, site_id: str, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    item = await session.get(Attachment, attachment_id)
    if not item or item.site_id != site_id:
        raise HTTPException(404, "Fichier introuvable")
    path = UPLOAD_DIR / item.id
    if not path.is_file():
        raise HTTPException(404, "Fichier absent")
    return FileResponse(path, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@app.post("/internal/codex/usage")
async def store_codex_usage(data: CodexUsageIn, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(CodexUsage, 1)
    if not row:
        row = CodexUsage(id=1)
        session.add(row)
    row.windows_json = json.dumps([window.model_dump() for window in data.windows])
    row.updated_at = now()
    await session.commit()
    return {"ok": True}


@app.post("/internal/codex/models")
async def store_codex_models(data: CodexCatalogIn, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(CodexCatalog, 1)
    if not row:
        row = CodexCatalog(id=1)
        session.add(row)
    row.models_json = json.dumps([model.model_dump() for model in data.models])
    row.updated_at = now()
    await session.commit()
    return {"ok": True}


@app.get("/api/admin/codex/usage")
async def admin_codex_usage(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(CodexUsage, 1)
    return {"windows": json.loads(row.windows_json) if row else [],
            "updated_at": row.updated_at.isoformat() if row else None,
            "stale": not row or row.updated_at < now() - timedelta(minutes=3)}


@app.get("/api/admin/codex/model")
async def admin_codex_model(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    row = await session.get(CodexSettings, 1)
    catalog = await session.get(CodexCatalog, 1)
    return {"model": row.model if row else None,
            "models": json.loads(catalog.models_json) if catalog else [],
            "updated_at": catalog.updated_at.isoformat() if catalog else None,
            "stale": not catalog or catalog.updated_at < now() - timedelta(minutes=10)}


@app.put("/api/admin/codex/model")
async def admin_set_codex_model(data: CodexModelIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    model = (data.model or "").strip() or None
    if model and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", model):
        raise HTTPException(422, "Nom de modèle Codex invalide")
    if model:
        catalog = await session.get(CodexCatalog, 1)
        if not catalog or catalog.updated_at < now() - timedelta(minutes=10):
            raise HTTPException(503, "Catalogue Codex indisponible. Réessayez après sa synchronisation.")
        if model not in {item["id"] for item in json.loads(catalog.models_json)}:
            raise HTTPException(422, "Ce modèle n'est pas disponible pour le compte Codex du serveur")
    row = await session.get(CodexSettings, 1)
    if not row:
        row = CodexSettings(id=1)
        session.add(row)
    row.model = model
    session.add(AuditEvent(actor_user_id=actor.id, action="codex_model_updated"))
    await session.commit()
    return {"model": model}


@app.post("/internal/backups/policy")
async def internal_backup_policy(_: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    return {"max_backups_per_site": (await settings_row(session)).max_backups_per_site}


@app.post("/internal/sites/{site_id}/backup-eligibility")
async def internal_backup_eligibility(site_id: str, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, site_id)
    if not site:
        return {"allowed": False}
    try:
        await require_idle_site(site, session)
        return {"allowed": True}
    except HTTPException:
        return {"allowed": False}


@app.post("/internal/sites/{site_id}/schedule-backup")
async def internal_schedule_backup(site_id: str, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site_id})
    site = await session.get(Site, site_id)
    if not site:
        return {"queued": False}
    try:
        await require_idle_site(site, session)
    except HTTPException:
        return {"queued": False}
    session.add(Job(site_id=site.id, kind="backup", payload=json.dumps({"source": "scheduled"})))
    await session.commit()
    return {"queued": True}


@app.post("/internal/backups/register")
async def internal_register_backup(data: BackupRegisterIn, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, data.site_id)
    if not site or not re.fullmatch(rf"{re.escape(data.site_id)}-\d{{8}}T\d{{6}}Z(?:-[0-9a-f]{{8}})?\.wps1", data.filename):
        raise HTTPException(422, "Archive de site invalide")
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
    row = await session.scalar(select(BackupRecord).where(BackupRecord.filename == data.filename))
    if not row:
        stamp = data.filename[len(data.site_id) + 1:len(data.site_id) + 17]
        created = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        row = BackupRecord(site_id=site.id, filename=data.filename, source=data.source,
            size_bytes=data.size_bytes, created_at=created)
        session.add(row)
        await session.flush()
    settings = await settings_row(session)
    rows = (await session.scalars(select(BackupRecord).where(BackupRecord.site_id == site.id,
        BackupRecord.status == "available").order_by(BackupRecord.created_at.desc(), BackupRecord.filename.desc()))).all()
    prune = [] if data.preserve_existing else rows[settings.max_backups_per_site:]
    for old in prune:
        old.status = "deleted"
    await session.commit()
    return {"id": row.id, "prune": [old.filename for old in prune]}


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
            stale_site = await session.get(Site, stale.site_id)
            stale_owner = await session.get(User, stale_site.user_id)
            if stale_owner.deletion_pending and stale.kind != "delete_site":
                stale.status = "stopped"
                stale.lease_until = None
                stale.finished_at = now()
                continue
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
        owner = await session.get(User, site.user_id)
        if owner.deletion_pending and row.kind != "delete_site":
            row.status = "stopped"
            row.lease_until = None
            row.finished_at = now()
            return Response(status_code=204)
        if row.kind == "provision":
            site.status = "provisioning"
        elif row.kind == "verify":
            site.status = "reviewing"
        elif row.kind in {"backup", "restore", "delete_backup"}:
            if row.attempts == 1:
                site.resume_status = site.status
            site.status = {"backup": "backing_up", "restore": "restoring", "delete_backup": "deleting_backup"}[row.kind]
        elif row.kind == "delete_site":
            site.status = "deleting_site"
        elif row.kind == "stop":
            site.status = "stopping"
        elif row.kind == "start":
            site.status = "starting"
        else:
            site.status = "updating" if site.revision else "building"
        site.updated_at = now()
        stage = {"provision": "Préparation de WordPress", "verify": "Vérification du site public", "stop": "Arrêt du site", "start": "Démarrage du site", "backup": "Sauvegarde en cours", "restore": "Restauration en cours", "delete_backup": "Suppression de la sauvegarde", "delete_site": "Suppression du site"}.get(row.kind, "Modification en cours")
        session.add(Event(site_id=site.id, kind="stage", text=stage))
        payload = json.loads(row.payload)
        if row.kind == "delete_site":
            payload["log_job_ids"] = (await session.scalars(select(Job.id).where(Job.site_id == site.id))).all()
        if payload.get("backup_id"):
            backup = await session.get(BackupRecord, payload["backup_id"])
            if not backup or backup.site_id != site.id:
                raise HTTPException(409, "Sauvegarde absente")
            payload["backup_filename"] = backup.filename
        if payload.get("message_id"):
            message = await session.get(Message, payload["message_id"])
            payload["message"] = message.content if message and message.site_id == site.id else ""
            payload["message_targets"] = json.loads(message.context or "[]") if message and message.site_id == site.id else []
            attachment_ids = json.loads(message.attachments_json or "[]") if message and message.site_id == site.id else []
            attached = (await session.scalars(select(Attachment).where(Attachment.site_id == site.id, Attachment.id.in_(attachment_ids)))).all() if attachment_ids else []
            payload["message_attachments"] = [{"id": item.id, "name": item.filename, "mime": item.mime,
                "size": item.size_bytes, "sha256": item.sha256} for item in attached]
        codex_settings = await session.get(CodexSettings, 1)
        return {"id": row.id, "kind": row.kind, "site": site_json(site), "owner_email": owner.email, "reference_url": site.reference_url, "payload": payload, "thread_id": site.codex_thread_id,
                "codex_model": codex_settings.model if codex_settings else None}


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
    owner = await session.get(User, site.user_id)
    provisioned = row.kind == "provision" and data.status == "done" and not owner.deletion_pending
    built = row.kind == "build" and data.status == "done" and not owner.deletion_pending
    if provisioned:
        site.status, default_stage = "building", "WordPress prêt"
    elif built:
        site.status, default_stage = "reviewing", "Vérification HTTPS"
    elif row.kind in {"backup", "delete_backup"}:
        site.status = site.resume_status or "published"
        default_stage = "Sauvegarde terminée" if row.kind == "backup" and data.status == "done" else "Sauvegarde supprimée" if data.status == "done" else "Opération de sauvegarde échouée"
    elif row.kind == "restore" and data.status == "done":
        site.status, default_stage = site.resume_status or "published", "Site restauré"
        site.revision += 1
        site.source_commit = None
        site.codex_thread_id = None
        await session.execute(delete(QualityReview).where(QualityReview.site_id == site.id))
    elif row.kind == "delete_site" and data.status == "done":
        site.status, default_stage = "deleted", "Site supprimé"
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
    if data.reply and row.kind != "delete_site":
        session.add(Message(site_id=site.id, role="assistant", content=data.reply[:12000]))
    if row.kind == "delete_backup" and data.status == "done":
        await session.execute(delete(BackupRecord).where(BackupRecord.id == json.loads(row.payload)["backup_id"], BackupRecord.site_id == site.id))
    if row.kind == "delete_backup" and data.status == "failed":
        item = await session.get(BackupRecord, json.loads(row.payload)["backup_id"])
        if item:
            item.status = "available"
    if row.kind == "delete_site" and data.status == "done":
        await purge_site_data(site, session)
        if owner.deletion_pending and not await session.scalar(select(Site.id).where(Site.user_id == owner.id).limit(1)):
            await purge_user_data(owner, session)
        await session.commit()
        return {"ok": True}
    if owner.deletion_pending and row.kind != "delete_site":
        site.status = "deleting_site"
        site.current_stage = "Suppression du compte demandée"
    if row.kind != "delete_site" or data.status != "done":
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


@app.post("/internal/sites/{site_id}/quality")
async def internal_site_quality(site_id: str, data: dict, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    if not await session.get(Site, site_id):
        raise HTTPException(404)
    if not isinstance(data.get("issues"), list) or not isinstance(data.get("warnings"), list) or not isinstance(data.get("pages_reviewed"), int):
        raise HTTPException(422, "Rapport de qualité invalide")
    if len(data["issues"]) > 100 or len(data["warnings"]) > 100 or data["pages_reviewed"] > 100:
        raise HTTPException(422, "Rapport de qualité trop grand")
    payload = json.dumps(data, ensure_ascii=False)
    if len(payload) > 80_000:
        raise HTTPException(413, "Rapport de qualité trop grand")
    row = await session.get(QualityReview, site_id)
    if row:
        row.report_json = payload
        row.checked_at = now()
    else:
        session.add(QualityReview(site_id=site_id, report_json=payload))
    await session.commit()
    return {"ok": True}


@app.post("/internal/jobs/{job_id}/progress")
async def internal_job_progress(job_id: str, data: JobProgressIn, _: Annotated[None, Depends(provisioner_auth)], session: Annotated[AsyncSession, Depends(db)]):
    job = await session.get(Job, job_id)
    if not job or job.kind != "build" or job.status != "running" or not job.started_at:
        raise HTTPException(409, "Tâche Codex inactive")
    text = data.text.strip()
    if not text:
        raise HTTPException(422, "Message de progression vide")
    last = await session.scalar(select(Message).where(Message.site_id == job.site_id, Message.role == "progress")
                                .order_by(Message.created_at.desc()).limit(1))
    if last and last.created_at >= now() - timedelta(seconds=10):
        return {"stored": False}
    count = await session.scalar(select(func.count(Message.id)).where(Message.site_id == job.site_id, Message.role == "progress",
                                                                  Message.created_at >= job.started_at))
    if count >= 30:
        return {"stored": False}
    session.add(Message(site_id=job.site_id, role="progress", content=text))
    session.add(Event(site_id=job.site_id, kind="chat_progress", text="L’assistant a partagé une étape de son travail"))
    await session.commit()
    return {"stored": True}


@app.get("/api/admin/overview")
async def admin_overview(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    return {
        "users": await session.scalar(select(func.count(User.id))),
        "sites": await session.scalar(select(func.count(Site.id))),
        "published": await session.scalar(select(func.count(Site.id)).where(Site.status == "published")),
        "failed": await session.scalar(select(func.count(Site.id)).where(Site.status == "failed")),
        "pending_jobs": await session.scalar(select(func.count(Job.id)).where(Job.status == "pending")),
        "running_jobs": await session.scalar(select(func.count(Job.id)).where(Job.status == "running")),
        "paid_payments": await session.scalar(select(func.count(Payment.id)).where(Payment.status == "paid")),
        "active_subscriptions": await session.scalar(select(func.count(Subscription.user_id)).where(Subscription.status == "active", Subscription.current_period_end > now())),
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
        result.append({"id": user.id, "email": user.email, "is_admin": user.is_admin, "is_disabled": user.is_disabled, "deletion_pending": user.deletion_pending, "sites": count, "created_at": user.created_at.isoformat(), "billing": await entitlement(user, session), "verification_required": user.verification_required, "email_verified": bool(user.email_verified_at)})
    return result


@app.get("/api/admin/billing")
async def admin_billing(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    settings = await settings_row(session)
    plans = (await session.scalars(select(Plan).order_by(Plan.amount))).all()
    payments = (await session.execute(select(Payment, User.email).join(User, Payment.user_id == User.id).order_by(Payment.created_at.desc()).limit(100))).all()
    subscriptions = (await session.execute(select(Subscription, User.email).join(User, Subscription.user_id == User.id).order_by(Subscription.current_period_end.desc()).limit(100))).all()
    return {"settings": {"trial_days": settings.trial_days, "trial_site_limit": settings.trial_site_limit, "global_site_limit": settings.global_site_limit, "max_backups_per_site": settings.max_backups_per_site,
                "fedapay_environment": settings.fedapay_environment, "fedapay_public_key": settings.fedapay_public_key,
                "fedapay_secret_configured": bool(settings.fedapay_secret_ciphertext), "webhook_configured": bool(settings.webhook_token_ciphertext),
                "webhook_url": f"{PUBLIC_URL}/api/billing/fedapay/webhook"},
            "plans": [plan_json(p) for p in plans],
            "payments": [{**payment_json(p), "email": email} for p, email in payments],
            "subscriptions": [{"email": email, "plan_id": s.plan_id, "status": s.status,
                "site_limit": s.site_limit, "current_period_end": s.current_period_end.isoformat()} for s, email in subscriptions]}


@app.get("/api/admin/smtp")
async def admin_smtp(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    settings = await smtp_settings_row(session)
    return {"enabled": settings.enabled, "ready": smtp_ready(settings), "host": settings.host,
        "port": settings.port, "tls_mode": settings.tls_mode, "username": settings.username,
        "sender": settings.sender, "password_configured": bool(settings.password_ciphertext)}


@app.put("/api/admin/smtp")
async def admin_update_smtp(data: SmtpSettingsIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    settings = await smtp_settings_row(session)
    if data.enabled and (not data.host or not data.sender or (data.username and not (data.password or settings.password_ciphertext))):
        raise HTTPException(422, "Hôte, expéditeur et mot de passe si authentification SMTP sont requis")
    settings.enabled = data.enabled
    settings.host = data.host or None
    settings.port = data.port
    settings.tls_mode = data.tls_mode
    settings.username = data.username or None
    settings.sender = str(data.sender) if data.sender else None
    if data.password:
        settings.password_ciphertext = encrypt_billing_secret("smtp_password", data.password)
    session.add(AuditEvent(actor_user_id=actor.id, action="smtp_settings_updated"))
    await session.commit()
    return {"ready": smtp_ready(settings)}


@app.post("/api/admin/smtp/test")
async def admin_test_smtp(request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    settings = await smtp_settings_row(session)
    if not smtp_ready(settings):
        raise HTTPException(503, "SMTP non configuré")
    try:
        await asyncio.to_thread(send_mail, host=settings.host, port=settings.port, tls_mode=settings.tls_mode,
            username=settings.username, password=decrypt_billing_secret("smtp_password", settings.password_ciphertext),
            sender=settings.sender, recipient=actor.email, subject="Test SMTP Wpsass",
            body="Si vous recevez cet e-mail, l'envoi SMTP de Wpsass fonctionne.")
    except Exception as exc:
        raise HTTPException(502, "Échec de l'envoi de l'e-mail de test") from exc
    session.add(AuditEvent(actor_user_id=actor.id, action="smtp_test_sent"))
    await session.commit()
    return {"sent": True}


@app.post("/api/admin/billing/payments/{payment_id}/verify")
async def admin_verify_payment(payment_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    payment = await session.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Paiement introuvable")
    result = await reconcile_payment(payment, session)
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_payment_verified", target_user_id=payment.user_id))
    await session.commit()
    return result


@app.put("/api/admin/billing/settings")
async def admin_billing_settings(data: BillingSettingsIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    settings = await settings_row(session)
    if data.fedapay_environment != settings.fedapay_environment and (not data.fedapay_secret_key or not data.fedapay_public_key):
        raise HTTPException(422, "Fournissez les deux clés de ce nouvel environnement")
    settings.trial_days = data.trial_days
    settings.trial_site_limit = data.trial_site_limit
    settings.global_site_limit = data.global_site_limit
    settings.max_backups_per_site = data.max_backups_per_site
    settings.fedapay_environment = data.fedapay_environment
    if data.fedapay_public_key:
        settings.fedapay_public_key = data.fedapay_public_key.strip()
    if data.fedapay_secret_key:
        settings.fedapay_secret_ciphertext = encrypt_billing_secret("fedapay_secret", data.fedapay_secret_key.strip())
    session.add(AuditEvent(actor_user_id=actor.id, action="billing_settings_updated"))
    await session.commit()
    return {"ok": True}


@app.post("/api/admin/billing/webhook-token")
async def admin_billing_webhook_token(request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    settings = await settings_row(session)
    token = secrets.token_urlsafe(48)
    settings.webhook_token_ciphertext = encrypt_billing_secret("webhook_token", token)
    session.add(AuditEvent(actor_user_id=actor.id, action="billing_webhook_token_rotated"))
    await session.commit()
    return Response(content=json.dumps({"header": "X-Wpsass-Webhook-Key", "token": token}), media_type="application/json", headers={"Cache-Control": "no-store"})


@app.post("/api/admin/billing/plans", status_code=201)
async def admin_create_plan(data: PlanIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    plan = Plan(**data.model_dump())
    session.add(plan)
    await session.flush()
    session.add(AuditEvent(actor_user_id=actor.id, action="billing_plan_created"))
    await session.commit()
    return plan_json(plan)


@app.put("/api/admin/billing/plans/{plan_id}")
async def admin_update_plan(plan_id: str, data: PlanIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(404, "Offre introuvable")
    for key, value in data.model_dump().items():
        setattr(plan, key, value)
    session.add(AuditEvent(actor_user_id=actor.id, action="billing_plan_updated"))
    await session.commit()
    return plan_json(plan)


@app.post("/api/admin/users/{user_id}/trial")
async def admin_extend_trial(user_id: str, data: AdminTrialIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    user = await session.get(User, user_id)
    if not user or user.is_admin:
        raise HTTPException(404, "Client introuvable")
    user.trial_ends_at = now() + timedelta(days=data.days_from_now)
    session.add(AuditEvent(actor_user_id=actor.id, action="client_trial_updated", target_user_id=user.id))
    await session.commit()
    return {"trial_ends_at": user.trial_ends_at.isoformat()}


@app.post("/api/admin/users/{user_id}/verify-email")
async def admin_verify_user_email(user_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    user = await session.get(User, user_id)
    if not user or user.is_admin:
        raise HTTPException(404, "Client introuvable")
    user.email_verified_at = now()
    session.add(AuditEvent(actor_user_id=actor.id, action="client_email_verified_by_admin", target_user_id=user.id))
    await session.commit()
    return {"email_verified": True}


@app.post("/api/admin/users/{user_id}/subscription")
async def admin_grant_subscription(user_id: str, data: AdminSubscriptionGrantIn, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    user = await session.get(User, user_id)
    if not user or user.is_admin:
        raise HTTPException(404, "Client introuvable")
    plan = await session.get(Plan, data.plan_id) if data.plan_id else None
    if data.plan_id and not plan:
        raise HTTPException(404, "Offre introuvable")
    site_limit = plan.site_limit if plan else data.site_limit
    subscription = await session.get(Subscription, user.id)
    end = now() + timedelta(days=data.days)
    if subscription:
        subscription.plan_id = plan.id if plan else None
        subscription.site_limit = site_limit
        subscription.current_period_end = end
        subscription.status = "active"
        subscription.last_payment_id = None
    else:
        session.add(Subscription(user_id=user.id, plan_id=plan.id if plan else None, site_limit=site_limit,
            current_period_end=end, status="active"))
    session.add(AuditEvent(actor_user_id=actor.id, action="client_subscription_granted", target_user_id=user.id))
    await session.commit()
    return {"current_period_end": end.isoformat()}


@app.post("/api/admin/users/{user_id}/subscription/cancel")
async def admin_cancel_subscription(user_id: str, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    subscription = await session.get(Subscription, user_id)
    if not subscription:
        raise HTTPException(404, "Abonnement introuvable")
    subscription.status = "canceled"
    session.add(AuditEvent(actor_user_id=actor.id, action="client_subscription_canceled", target_user_id=user_id))
    await session.commit()
    return {"status": "canceled"}


@app.get("/api/admin/sites")
async def admin_sites(_: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)], offset: int = 0):
    rows = (await session.execute(select(Site, User.email).join(User, Site.user_id == User.id).order_by(Site.created_at.desc()).offset(max(0, offset)).limit(100))).all()
    return [{**site_json(site), "owner_email": email} for site, email in rows]


@app.patch("/api/admin/users/{user_id}")
async def admin_update_user(user_id: str, data: AdminUserUpdate, request: Request, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    target = await session.get(User, user_id)
    if not target or target.is_admin or target.deletion_pending:
        raise HTTPException(404, "Client introuvable")
    target.is_disabled = data.disabled
    session.add(AuditEvent(actor_user_id=actor.id, action="client_disabled" if data.disabled else "client_enabled", target_user_id=target.id))
    await session.commit()
    return {"id": target.id, "disabled": target.is_disabled}


@app.delete("/api/admin/users/{user_id}", status_code=202)
async def admin_delete_user(user_id: str, data: dict, request: Request, identity: Annotated[tuple[User, User, LoginSession], Depends(session_identity)], session: Annotated[AsyncSession, Depends(db)]):
    check_origin(request)
    actor, _, login_session = identity
    if not actor.is_admin or login_session.impersonated_user_id:
        raise HTTPException(403, "Quittez l'impersonation pour supprimer un client")
    await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:user_id))"), {"user_id": user_id})
    user = await session.get(User, user_id)
    if not user or user.is_admin:
        raise HTTPException(404, "Client introuvable")
    if data.get("confirm_email") != user.email:
        raise HTTPException(422, "Saisissez exactement l'adresse e-mail du client")
    if user.deletion_pending:
        count = await session.scalar(select(func.count(Site.id)).where(Site.user_id == user.id))
        if not count:
            await purge_user_data(user, session)
            await session.commit()
        return {"queued": bool(count), "sites": count}
    user.deletion_pending = True
    user.is_disabled = True
    await session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    await session.execute(delete(AuthToken).where(AuthToken.user_id == user.id))
    await session.execute(sql_text("UPDATE login_sessions SET impersonated_user_id = NULL WHERE impersonated_user_id = :user_id"), {"user_id": user.id})
    sites = (await session.scalars(select(Site).where(Site.user_id == user.id).order_by(Site.created_at))).all()
    for site in sites:
        await session.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext(:site_id))"), {"site_id": site.id})
        await session.execute(delete(Job).where(Job.site_id == site.id, Job.status == "pending", Job.kind != "delete_site"))
        deletion = await session.scalar(select(Job.id).where(Job.site_id == site.id, Job.kind == "delete_site", Job.status.in_(["pending", "running"])))
        if not deletion:
            session.add(Job(site_id=site.id, kind="delete_site"))
        site.current_stage = "Suppression du compte demandée"
        session.add(Event(site_id=site.id, kind="stage", text=site.current_stage))
    if not sites:
        await purge_user_data(user, session)
    await session.commit()
    return {"queued": bool(sites), "sites": len(sites)}


@app.get("/api/admin/sites/{site_id}")
async def admin_site_detail(site_id: str, actor: Annotated[User, Depends(admin_actor)], session: Annotated[AsyncSession, Depends(db)]):
    site = await session.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site introuvable")
    owner = await session.get(User, site.user_id)
    jobs = (await session.scalars(select(Job).where(Job.site_id == site.id).order_by(Job.created_at.desc()).limit(50))).all()
    messages = (await session.scalars(select(Message).where(Message.site_id == site.id).order_by(Message.created_at.desc()).limit(50))).all()
    quality = await session.get(QualityReview, site.id)
    session.add(AuditEvent(actor_user_id=actor.id, action="admin_view_site", target_site_id=site.id, target_user_id=owner.id))
    await session.commit()
    return {"site": site_json(site), "owner_email": owner.email,
            "quality": {"checked_at": quality.checked_at.isoformat(), **json.loads(quality.report_json)} if quality else None,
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
    if not target or target.is_admin or target.deletion_pending:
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
    site.status = {"verify": "reviewing", "provision": "provisioning", "stop": "stopping", "start": "starting", "backup": "failed", "restore": "failed", "delete_backup": "failed", "delete_site": "failed"}.get(latest.kind, "building")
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
