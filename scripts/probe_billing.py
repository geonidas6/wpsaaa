"""Exercise billing boundaries without a real FedaPay charge."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    admin_token = secrets.token_urlsafe(32)
    customer_token = secrets.token_urlsafe(32)
    original_smtp_ready = platform.smtp_ready
    platform.smtp_ready = lambda _settings: False
    user_id = plan_id = payment_id = signup_id = None
    async with platform.Session() as session:
        admin = await session.scalar(select(platform.User).where(platform.User.is_admin == True))  # noqa: E712
        assert admin
        customer = platform.User(email=f"billing-probe-{secrets.token_hex(8)}@example.invalid",
            password_hash=platform.hash_password(secrets.token_urlsafe(24)),
            trial_ends_at=platform.now() - timedelta(seconds=1))
        session.add(customer)
        await session.flush()
        user_id = customer.id
        session.add_all([
            platform.LoginSession(user_id=admin.id, token_hash=platform.token_hash(admin_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=customer.id, token_hash=platform.token_hash(customer_token), expires_at=platform.now() + timedelta(minutes=10)),
        ])
        await session.commit()
    try:
        transport = httpx.ASGITransport(app=platform.app)
        async with httpx.AsyncClient(transport=transport, base_url=platform.PUBLIC_URL) as client:
            email = f"signup-billing-{secrets.token_hex(8)}@example.org"
            response = await client.post("/api/auth/signup", headers={"Origin": platform.PUBLIC_URL}, json={"email": email, "password": secrets.token_urlsafe(24)})
            assert response.status_code == 200, response.text
            signup_id = response.json()["id"]
            response = await client.get("/api/me")
            assert response.status_code == 200
            remaining = platform.datetime.fromisoformat(response.json()["billing"]["trial_ends_at"]) - platform.now()
            assert timedelta(days=6, hours=23) < remaining < timedelta(days=7, minutes=1)

            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}

            response = await client.get("/api/me", headers=headers(customer_token))
            assert response.status_code == 200 and not response.json()["billing"]["active"]
            response = await client.post(f"/api/admin/users/{user_id}/verify-email", headers=headers(admin_token))
            assert response.status_code == 200 and response.json()["email_verified"]
            response = await client.post("/api/sites", headers=headers(customer_token), json={
                "name": "Test essai expiré", "description": "Un site qui ne doit pas être créé après la fin de l’essai."})
            assert response.status_code == 402, response.text

            response = await client.get("/api/admin/billing", headers=headers(admin_token))
            assert response.status_code == 200, response.text
            assert (await client.get("/api/admin/billing", headers=headers(customer_token))).status_code == 403
            assert (await client.post("/api/billing/fedapay/webhook", json={"object": {"id": 1}})).status_code == 403
            settings = response.json()["settings"]
            assert settings["trial_days"] == 7
            assert "fedapay_secret_key" not in settings

            plan = {"name": "Offre test temporaire", "amount": 1000, "currency": "XOF", "duration_days": 30, "site_limit": 2, "enabled": False}
            response = await client.post("/api/admin/billing/plans", headers=headers(admin_token), json=plan)
            assert response.status_code == 201, response.text
            plan_id = response.json()["id"]
            response = await client.post("/api/billing/checkout", headers=headers(customer_token), json={"plan_id": plan_id})
            assert response.status_code == 404
            plan["enabled"] = True
            response = await client.put(f"/api/admin/billing/plans/{plan_id}", headers=headers(admin_token), json=plan)
            assert response.status_code == 200, response.text
            response = await client.get("/api/billing", headers=headers(customer_token))
            assert any(row["id"] == plan_id for row in response.json()["plans"])
            if not response.json()["checkout_ready"]:
                response = await client.post("/api/billing/checkout", headers=headers(customer_token), json={"plan_id": plan_id})
                assert response.status_code == 503

            response = await client.post(f"/api/admin/users/{user_id}/subscription", headers=headers(admin_token), json={"plan_id": plan_id, "days": 30})
            assert response.status_code == 200, response.text
            response = await client.get("/api/me", headers=headers(customer_token))
            assert response.json()["billing"]["subscribed"] and response.json()["billing"]["site_limit"] == 2
            response = await client.post(f"/api/admin/users/{user_id}/subscription/cancel", headers=headers(admin_token))
            assert response.status_code == 200
            response = await client.get("/api/me", headers=headers(customer_token))
            assert not response.json()["billing"]["active"]
            response = await client.post(f"/api/admin/users/{user_id}/subscription", headers=headers(admin_token), json={"plan_id": plan_id, "days": 30})
            assert response.status_code == 200

            response = await client.put("/api/admin/billing/settings", headers=headers(admin_token), json={
                "trial_days": 7, "trial_site_limit": settings["trial_site_limit"],
                "global_site_limit": settings["global_site_limit"],
                "max_backups_per_site": settings["max_backups_per_site"],
                "fedapay_environment": settings["fedapay_environment"],
                "fedapay_public_key": settings["fedapay_public_key"], "fedapay_secret_key": None})
            assert response.status_code == 200, response.text

        # A provider callback never grants access by itself. Verification against
        # the provider activates once, even if a webhook and browser retry race.
        async with platform.Session() as session:
            payment_id = platform.uid()
            session.add(platform.Payment(id=payment_id, user_id=user_id, plan_id=plan_id,
                provider_transaction_id="987654321", provider_secret_ciphertext=platform.encrypt_billing_secret(f"payment:{payment_id}", "test-key"),
                environment="live", amount=1000, currency="XOF", duration_days=30, site_limit=2, status="pending"))
            await session.commit()
            payment = await session.get(platform.Payment, payment_id)
            original_request = platform.fedapay_request

            async def provider(_environment, _secret, _method, _path):
                return {"id": 987654321, "amount": 1000, "currency": {"iso": "XOF"},
                    "custom_metadata": {"wpsass_payment_id": payment_id}, "status": "approved"}

            platform.fedapay_request = provider
            try:
                await platform.reconcile_payment(payment, session)
                first_end = (await session.get(platform.Subscription, user_id)).current_period_end
                await platform.reconcile_payment(payment, session)
                second_end = (await session.get(platform.Subscription, user_id)).current_period_end
                assert first_end == second_end
                assert (await session.get(platform.Payment, payment_id)).status == "paid"
                sandbox_id = platform.uid()
                session.add(platform.Payment(id=sandbox_id, user_id=user_id, plan_id=plan_id,
                    provider_transaction_id="987654322", provider_secret_ciphertext=platform.encrypt_billing_secret(f"payment:{sandbox_id}", "test-key"),
                    environment="sandbox", amount=1000, currency="XOF", duration_days=30, site_limit=2, status="pending"))
                await session.commit()

                async def sandbox_provider(_environment, _secret, _method, _path):
                    return {"id": 987654322, "amount": 1000, "status": "approved"}

                platform.fedapay_request = sandbox_provider
                await platform.reconcile_payment(await session.get(platform.Payment, sandbox_id), session)
                assert (await session.get(platform.Payment, sandbox_id)).status == "test_paid"
                assert (await session.get(platform.Subscription, user_id)).current_period_end == second_end
            finally:
                platform.fedapay_request = original_request
        print("billing_trial", True, "plans", True, "checkout_guard", True, "admin_grant", True, "provider_idempotency", True, "sandbox_isolation", True)
    finally:
        platform.smtp_ready = original_smtp_ready
        async with platform.Session() as session:
            await session.execute(delete(platform.AuditEvent).where((platform.AuditEvent.actor_user_id == user_id) | (platform.AuditEvent.target_user_id == user_id)))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.token_hash == platform.token_hash(admin_token)))
            await session.execute(delete(platform.Payment).where(platform.Payment.user_id == user_id))
            await session.execute(delete(platform.Subscription).where(platform.Subscription.user_id == user_id))
            if plan_id:
                await session.execute(delete(platform.Plan).where(platform.Plan.id == plan_id))
            if user_id:
                await session.execute(delete(platform.User).where(platform.User.id == user_id))
            if signup_id:
                await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == signup_id))
                await session.execute(delete(platform.User).where(platform.User.id == signup_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
