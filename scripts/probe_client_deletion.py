"""Exercise administrator deletion of a disposable client and two DB-only tenants."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    admin_token, client_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    suffix = secrets.token_hex(6)
    async with platform.Session() as session:
        admin = platform.User(email=f"delete-admin-{suffix}@example.org", password_hash="test", is_admin=True)
        client = platform.User(email=f"delete-client-{suffix}@example.org", password_hash="test", trial_ends_at=platform.now() + timedelta(days=7))
        plan = platform.Plan(name=f"Suppression test {suffix}", amount=100, currency="XOF", enabled=False)
        session.add_all([admin, client, plan])
        await session.flush()
        sites = [platform.Site(user_id=client.id, name=f"Site temporaire {n}", slug=f"delete-probe-{suffix}-{n}", description="Site de test sans conteneur", status="published") for n in (1, 2)]
        session.add_all(sites)
        session.add_all([
            platform.LoginSession(user_id=admin.id, token_hash=platform.token_hash(admin_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=client.id, token_hash=platform.token_hash(client_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.Payment(user_id=client.id, plan_id=plan.id, provider_secret_ciphertext="test", environment="sandbox", amount=100, currency="XOF", duration_days=30, site_limit=2, status="declined"),
            platform.Subscription(user_id=client.id, plan_id=plan.id, site_limit=2, current_period_end=platform.now() + timedelta(days=30), status="active"),
        ])
        await session.commit()
        admin_id, client_id, plan_id = admin.id, client.id, plan.id
        site_ids = [site.id for site in sites]
        client_email = client.email
    completed = False
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as http:
            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}

            url = f"/api/admin/users/{client_id}"
            assert (await http.request("DELETE", url, headers=headers(client_token), json={"confirm_email": client_email})).status_code == 403
            assert (await http.request("DELETE", url, headers=headers(admin_token), json={"confirm_email": "incorrect@example.org"})).status_code == 422
            response = await http.request("DELETE", url, headers=headers(admin_token), json={"confirm_email": client_email})
            assert response.status_code == 202 and response.json()["sites"] == 2, response.text
            assert (await http.get("/api/me", headers=headers(client_token))).status_code == 401
            for _ in range(60):
                await asyncio.sleep(1)
                async with platform.Session() as session:
                    remaining = await session.get(platform.User, client_id)
                    site_count = await session.scalar(select(platform.func.count(platform.Site.id)).where(platform.Site.user_id == client_id))
                if remaining is None and site_count == 0:
                    break
            assert remaining is None and site_count == 0, (remaining, site_count)
            async with platform.Session() as session:
                assert await session.scalar(select(platform.func.count(platform.Payment.id)).where(platform.Payment.user_id == client_id)) == 0
                assert await session.scalar(select(platform.func.count(platform.LoginSession.id)).where(platform.LoginSession.user_id == client_id)) == 0
                assert await session.scalar(select(platform.func.count(platform.Job.id)).where(platform.Job.site_id.in_(site_ids))) == 0
            completed = True
            print("client_and_two_sites_deleted", True, "sessions_payments_jobs_removed", True)
    finally:
        if not completed:
            print("Disposable client retained for incident inspection:", client_id, site_ids)
            raise RuntimeError("Client deletion probe did not complete")
        async with platform.Session() as session:
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == admin_id))
            await session.execute(delete(platform.User).where(platform.User.id == admin_id))
            await session.execute(delete(platform.Plan).where(platform.Plan.id == plan_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
