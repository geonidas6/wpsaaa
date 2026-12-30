"""Exercise profile updates, password rotation and Codex quota access with temporary accounts."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    old_ready = platform.smtp_ready
    platform.smtp_ready = lambda _settings: False
    password = secrets.token_urlsafe(24)
    new_password = secrets.token_urlsafe(24)
    first = secrets.token_urlsafe(32)
    second = secrets.token_urlsafe(32)
    admin_session = secrets.token_urlsafe(32)
    user_id = None
    async with platform.Session() as session:
        admin = await session.scalar(select(platform.User).where(platform.User.is_admin == True))  # noqa: E712
        assert admin
        user = platform.User(email=f"profile-{secrets.token_hex(8)}@example.org", password_hash=platform.hash_password(password), trial_ends_at=platform.now() + timedelta(days=7))
        session.add(user)
        await session.flush()
        user_id = user.id
        session.add_all([
            platform.LoginSession(user_id=user.id, token_hash=platform.token_hash(first), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=user.id, token_hash=platform.token_hash(second), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=admin.id, token_hash=platform.token_hash(admin_session), expires_at=platform.now() + timedelta(minutes=10)),
        ])
        await session.commit()
    try:
        transport = httpx.ASGITransport(app=platform.app)
        async with httpx.AsyncClient(transport=transport, base_url=platform.PUBLIC_URL) as client:
            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}

            new_email = f"changed-{secrets.token_hex(8)}@example.org"
            path = "/api/me/profile"
            data = {"full_name": "Client de recette", "phone": "+229 12345678", "email": new_email, "current_password": "wrong"}
            assert (await client.put(path, headers=headers(first), json=data)).status_code == 401
            data["current_password"] = password
            response = await client.put(path, headers=headers(first), json=data)
            assert response.status_code == 200 and response.json()["email_changed"], response.text
            profile = (await client.get("/api/me", headers=headers(first))).json()
            assert (profile["email"], profile["full_name"], profile["phone"]) == (new_email, "Client de recette", "+229 12345678")
            assert (await client.get("/api/admin/codex/usage", headers=headers(first))).status_code == 403
            assert (await client.get("/api/admin/codex/usage", headers=headers(admin_session))).status_code == 200
            response = await client.put("/api/me/password", headers=headers(first), json={"current_password": password, "new_password": new_password})
            assert response.status_code == 200, response.text
            assert (await client.get("/api/me", headers=headers(second))).status_code == 401
            assert (await client.get("/api/me", headers=headers(first))).status_code == 200
            assert (await client.put("/api/me/password", headers=headers(first), json={"current_password": password, "new_password": secrets.token_urlsafe(24)})).status_code == 401
            assert (await client.post("/api/auth/login", headers={"Origin": platform.PUBLIC_URL}, json={"email": new_email, "password": new_password})).status_code == 200
        print("profile_update", True, "password_rotation", True, "session_revocation", True, "quota_admin_only", True)
    finally:
        platform.smtp_ready = old_ready
        async with platform.Session() as session:
            await session.execute(delete(platform.AuditEvent).where((platform.AuditEvent.actor_user_id == user_id) | (platform.AuditEvent.target_user_id == user_id)))
            await session.execute(delete(platform.AuthToken).where(platform.AuthToken.user_id == user_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.token_hash == platform.token_hash(admin_session)))
            await session.execute(delete(platform.User).where(platform.User.id == user_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
