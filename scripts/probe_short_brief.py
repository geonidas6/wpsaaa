"""Check that a short customer brief can create a site without starting WordPress."""
import asyncio
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete

from app import main as platform


async def run():
    token = secrets.token_urlsafe(32)
    suffix = secrets.token_hex(6)
    site_ids = []
    async with platform.Session() as session:
        user = platform.User(email=f"brief-{suffix}@example.org", password_hash="test", trial_ends_at=platform.now() + timedelta(days=7))
        session.add(user)
        await session.flush()
        user_id = user.id
        session.add(platform.LoginSession(user_id=user_id, token_hash=platform.token_hash(token), expires_at=platform.now() + timedelta(minutes=10)))
        await session.commit()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as client:
            response = await client.post("/api/sites", headers={"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"},
                json={"name": f"Brief court {suffix}", "description": "Boutique", "language": "fr_FR", "reference_url": None})
            assert response.status_code == 201, response.text
            site_ids.append(response.json()["id"])
            print("short_brief_site_created", True)
            async with platform.Session() as session:
                await session.execute(delete(platform.Job).where(platform.Job.site_id == site_ids[-1]))
                await session.execute(delete(platform.Event).where(platform.Event.site_id == site_ids[-1]))
                await session.execute(delete(platform.Site).where(platform.Site.id == site_ids[-1]))
                await session.commit()
            site_ids.pop()
            response = await client.post("/api/sites", headers={"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"},
                json={"name": f"Refonte {suffix}", "description": "Refonte complète de https://iramis.com/", "language": "fr_FR", "reference_url": None})
            assert response.status_code == 201, response.text
            site_ids.append(response.json()["id"])
            async with platform.Session() as session:
                created = await session.get(platform.Site, site_ids[-1])
                assert created.reference_url == "https://iramis.com/", created.reference_url
            print("reference_detected_in_brief", True)
    finally:
        async with platform.Session() as session:
            for site_id in site_ids:
                await session.execute(delete(platform.Job).where(platform.Job.site_id == site_id))
                await session.execute(delete(platform.Event).where(platform.Event.site_id == site_id))
                await session.execute(delete(platform.Site).where(platform.Site.id == site_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
            await session.execute(delete(platform.User).where(platform.User.id == user_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
