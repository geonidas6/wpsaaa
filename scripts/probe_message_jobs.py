"""Verify a selected edit is attached to its queued Codex job; run with provisioner stopped."""
import asyncio
import json
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    token = secrets.token_urlsafe(32)
    user_id = site_id = None
    async with platform.Session() as session:
        user = platform.User(email=f"message-probe-{secrets.token_hex(8)}@example.org",
            password_hash=platform.hash_password(secrets.token_urlsafe(24)), trial_ends_at=platform.now() + timedelta(days=7))
        session.add(user)
        await session.flush()
        user_id = user.id
        site = platform.Site(user_id=user.id, name="Recette message", slug=f"message-probe-{secrets.token_hex(6)}",
            description="Site jetable pour vérifier la file.", status="published")
        session.add(site)
        await session.flush()
        site_id = site.id
        session.add(platform.LoginSession(user_id=user.id, token_hash=platform.token_hash(token), expires_at=platform.now() + timedelta(minutes=10)))
        await session.commit()
    try:
        headers = {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}
        transport = httpx.ASGITransport(app=platform.app)
        async with httpx.AsyncClient(transport=transport, base_url=platform.PUBLIC_URL) as client:
            response = await client.post(f"/api/sites/{site_id}/messages", headers=headers, json={
                "content": "Modifie le titre sélectionné.", "targets": [{"page": "/", "selector": "#articles h2",
                "elementor_id": "def1234", "tag": "h2", "text": "Autres escapades", "instruction": "Mets ce titre en rouge"}]})
            assert response.status_code == 200, response.text
            message_id = response.json()["id"]
            site_response = await client.get(f"/api/sites/{site_id}", headers=headers)
            assert site_response.json()["active_job"] == {"kind": "build", "status": "pending"}
        async with platform.Session() as session:
            job = await session.scalar(select(platform.Job).where(platform.Job.site_id == site_id))
            message = await session.get(platform.Message, message_id)
            assert json.loads(job.payload)["message_id"] == message_id
            assert json.loads(message.context)[0]["instruction"] == "Mets ce titre en rouge"
        print("message_job_link", True, "target_context", True, "pending_activity", True)
    finally:
        async with platform.Session() as session:
            await session.execute(delete(platform.Job).where(platform.Job.site_id == site_id))
            await session.execute(delete(platform.Event).where(platform.Event.site_id == site_id))
            await session.execute(delete(platform.Message).where(platform.Message.site_id == site_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
            await session.execute(delete(platform.Site).where(platform.Site.id == site_id))
            await session.execute(delete(platform.User).where(platform.User.id == user_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
