"""Exercise Codex model settings and a manual client subscription with disposable users."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete

from app import main as platform


async def run():
    admin_token, client_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    old_model = None
    old_row_exists = False
    async with platform.Session() as session:
        settings = await session.get(platform.CodexSettings, 1)
        if settings:
            old_model, old_row_exists = settings.model, True
        admin = platform.User(email=f"admin-control-{secrets.token_hex(6)}@example.invalid",
            password_hash="test", is_admin=True, trial_ends_at=platform.now() + timedelta(days=7))
        client = platform.User(email=f"client-control-{secrets.token_hex(6)}@example.invalid",
            password_hash="test", trial_ends_at=platform.now() + timedelta(days=7))
        session.add_all([admin, client])
        await session.flush()
        admin_id, client_id = admin.id, client.id
        session.add_all([
            platform.LoginSession(user_id=admin_id, token_hash=platform.token_hash(admin_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=client_id, token_hash=platform.token_hash(client_token), expires_at=platform.now() + timedelta(minutes=10)),
        ])
        await session.commit()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as http:
            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}
            assert (await http.get("/api/admin/codex/model", headers=headers(client_token))).status_code == 403
            assert (await http.post("/internal/codex/models", json={"models": [{"id": "example", "name": "Example"}]})).status_code == 403
            current = (await http.get("/api/admin/codex/model", headers=headers(admin_token))).json()
            assert current["models"], "Codex catalogue has not been synchronized"
            chosen = current["models"][0]["id"]
            assert (await http.put("/api/admin/codex/model", headers=headers(admin_token), json={"model": "unknown-model"})).status_code == 422
            response = await http.put("/api/admin/codex/model", headers=headers(admin_token), json={"model": chosen})
            assert response.status_code == 200, response.text
            assert response.json()["model"] == chosen
            response = await http.get("/api/admin/codex/model", headers=headers(admin_token))
            assert response.json()["model"] == chosen
            assert len(response.json()["models"]) >= 1
            response = await http.put("/api/admin/codex/model", headers=headers(admin_token), json={"model": None})
            assert response.status_code == 200 and response.json()["model"] is None
            response = await http.post(f"/api/admin/users/{client_id}/subscription", headers=headers(admin_token),
                json={"plan_id": None, "days": 30, "site_limit": 5})
            assert response.status_code == 200, response.text
            async with platform.Session() as session:
                subscription = await session.get(platform.Subscription, client_id)
                assert subscription and subscription.plan_id is None and subscription.site_limit == 5
            print("codex_model_admin_only", True, "manual_subscription_without_plan", True)
    finally:
        async with platform.Session() as session:
            settings = await session.get(platform.CodexSettings, 1)
            if settings:
                if old_row_exists:
                    settings.model = old_model
                else:
                    await session.delete(settings)
            await session.execute(delete(platform.Subscription).where(platform.Subscription.user_id == client_id))
            await session.execute(delete(platform.AuditEvent).where(platform.AuditEvent.actor_user_id == admin_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id.in_([admin_id, client_id])))
            await session.execute(delete(platform.User).where(platform.User.id.in_([admin_id, client_id])))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
