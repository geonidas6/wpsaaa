"""Exercise verification and password recovery with a mocked SMTP transport."""
import asyncio
import re
import secrets

import httpx
from sqlalchemy import delete

from app import main as platform


async def run():
    sent = []
    original_ready = platform.smtp_ready
    original_send = platform.send_mail
    platform.smtp_ready = lambda _settings: True
    platform.send_mail = lambda **message: sent.append(message)
    user_id = None
    try:
        transport = httpx.ASGITransport(app=platform.app)
        async with httpx.AsyncClient(transport=transport, base_url=platform.PUBLIC_URL) as client:
            email = f"auth-probe-{secrets.token_hex(8)}@example.org"
            password = secrets.token_urlsafe(24)
            origin = {"Origin": platform.PUBLIC_URL}
            response = await client.post("/api/auth/signup", headers=origin, json={"email": email, "password": password})
            assert response.status_code == 200 and response.json()["verification_sent"], response.text
            user_id = response.json()["id"]
            response = await client.get("/api/me")
            assert response.json()["verification_required"] and not response.json()["email_verified"]
            response = await client.post("/api/sites", headers=origin, json={"name": "Vérification requise", "description": "Ce site ne doit pas être créé avant la vérification."})
            assert response.status_code == 403
            assert len(sent) == 1 and sent[0]["recipient"] == email
            verify_token = re.search(r"#verify=([A-Za-z0-9_-]+)", sent[-1]["body"]).group(1)
            response = await client.post("/api/auth/verify", headers=origin, json={"token": verify_token})
            assert response.status_code == 200
            assert (await client.post("/api/auth/verify", headers=origin, json={"token": verify_token})).status_code == 400
            assert (await client.get("/api/me")).json()["email_verified"]

            response = await client.post("/api/auth/recovery", headers=origin, json={"email": email})
            assert response.status_code == 200 and len(sent) == 2
            response = await client.post("/api/auth/recovery", headers=origin, json={"email": "unknown-recovery@example.org"})
            assert response.status_code == 200 and len(sent) == 2
            reset_token = re.search(r"#reset=([A-Za-z0-9_-]+)", sent[-1]["body"]).group(1)
            new_password = secrets.token_urlsafe(24)
            response = await client.post("/api/auth/reset", headers=origin, json={"token": reset_token, "password": new_password})
            assert response.status_code == 200
            assert (await client.get("/api/me")).status_code == 401
            assert (await client.post("/api/auth/reset", headers=origin, json={"token": reset_token, "password": new_password})).status_code == 400
            response = await client.post("/api/auth/login", headers=origin, json={"email": email, "password": new_password})
            assert response.status_code == 200 and (await client.get("/api/me")).status_code == 200
        print("signup_without_blocking", True, "verification", True, "recovery_generic", True, "reset_one_time", True)
    finally:
        platform.smtp_ready = original_ready
        platform.send_mail = original_send
        if user_id:
            async with platform.Session() as session:
                await session.execute(delete(platform.AuthToken).where(platform.AuthToken.user_id == user_id))
                await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
                await session.execute(delete(platform.User).where(platform.User.id == user_id))
                await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
