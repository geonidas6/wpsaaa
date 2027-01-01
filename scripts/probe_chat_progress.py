"""Check that Codex progress reaches only the owning site's chat."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    owner_token = secrets.token_urlsafe(32)
    other_token = secrets.token_urlsafe(32)
    unique = secrets.token_hex(8)
    async with platform.Session() as session:
        owner = platform.User(email=f"progress-owner-{unique}@example.invalid", password_hash="test")
        other = platform.User(email=f"progress-other-{unique}@example.invalid", password_hash="test")
        session.add_all([owner, other])
        await session.flush()
        site = platform.Site(user_id=owner.id, name="Progress probe", slug=f"progress-{unique}", description="Test", status="updating")
        session.add(site)
        await session.flush()
        job = platform.Job(site_id=site.id, kind="build", status="running", started_at=platform.now(), lease_until=platform.now() + timedelta(minutes=5))
        session.add_all([
            job,
            platform.LoginSession(user_id=owner.id, token_hash=platform.token_hash(owner_token), expires_at=platform.now() + timedelta(minutes=5)),
            platform.LoginSession(user_id=other.id, token_hash=platform.token_hash(other_token), expires_at=platform.now() + timedelta(minutes=5)),
        ])
        await session.commit()
        site_id, job_id, owner_id, other_id = site.id, job.id, owner.id, other.id
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as http:
            url = f"/internal/jobs/{job_id}/progress"
            assert (await http.post(url, json={"text": "Je vérifie la page Contact."})).status_code == 403
            auth = {"X-Provisioner-Token": platform.PROVISIONER_TOKEN}
            response = await http.post(url, headers=auth, json={"text": "Je vérifie la page Contact."})
            assert response.status_code == 200 and response.json()["stored"], response.text
            response = await http.post(url, headers=auth, json={"text": "Je vérifie la page Contact."})
            assert response.status_code == 200 and not response.json()["stored"]
            owner_headers = {"Cookie": f"wpsass_session={owner_token}"}
            other_headers = {"Cookie": f"wpsass_session={other_token}"}
            messages = (await http.get(f"/api/sites/{site_id}/messages", headers=owner_headers)).json()
            assert len(messages) == 1 and messages[0]["role"] == "progress"
            assert messages[0]["content"] == "Je vérifie la page Contact."
            assert (await http.get(f"/api/sites/{site_id}/messages", headers=other_headers)).status_code in {403, 404}
            async with platform.Session() as session:
                event = await session.scalar(select(platform.Event).where(platform.Event.site_id == site_id, platform.Event.kind == "chat_progress"))
                assert event
                row = await session.get(platform.Job, job_id)
                row.status = "done"
                await session.commit()
            assert (await http.post(url, headers=auth, json={"text": "Trop tard"})).status_code == 409
            print("chat_progress_auth_scope_dedup_lifecycle", True)
    finally:
        async with platform.Session() as session:
            await session.execute(delete(platform.Event).where(platform.Event.site_id == site_id))
            await session.execute(delete(platform.Message).where(platform.Message.site_id == site_id))
            await session.execute(delete(platform.Job).where(platform.Job.site_id == site_id))
            await session.execute(delete(platform.Site).where(platform.Site.id == site_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id.in_([owner_id, other_id])))
            await session.execute(delete(platform.User).where(platform.User.id.in_([owner_id, other_id])))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
