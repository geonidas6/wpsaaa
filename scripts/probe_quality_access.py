"""Verify quality reports stay site-scoped and appear in the admin detail."""
import asyncio
import json
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import delete

from app import main as platform


async def run():
    tokens = [secrets.token_urlsafe(32) for _ in range(3)]
    async with platform.Session() as session:
        users = [platform.User(email=f"quality-access-{secrets.token_hex(6)}@example.invalid", password_hash="test", is_admin=index == 2)
                 for index in range(3)]
        session.add_all(users)
        await session.flush()
        site = platform.Site(user_id=users[0].id, name="Quality access", slug=f"quality-access-{secrets.token_hex(5)}",
                             description="Test", status="reserved")
        session.add(site)
        await session.flush()
        for user, token in zip(users, tokens):
            session.add(platform.LoginSession(user_id=user.id, token_hash=platform.token_hash(token),
                                              expires_at=platform.now() + timedelta(minutes=10)))
        await session.commit()
        site_id, user_ids = site.id, [user.id for user in users]
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as http:
            headers = lambda token: {"Cookie": f"wpsass_session={token}", "Origin": platform.PUBLIC_URL}
            report = {"issues": ["Image sans attribut alt"], "warnings": [], "pages_reviewed": 3,
                      "commerce_checks": {"cart": "not_tested"}, "products": 0, "product_photos": 0}
            assert (await http.post(f"/internal/sites/{site_id}/quality", json=report)).status_code == 403
            response = await http.post(f"/internal/sites/{site_id}/quality", json=report,
                                       headers={"X-Provisioner-Token": platform.PROVISIONER_TOKEN})
            assert response.status_code == 200, response.text
            response = await http.get(f"/api/sites/{site_id}/quality", headers=headers(tokens[0]))
            assert response.status_code == 200 and response.json()["issues"] == report["issues"]
            assert (await http.get(f"/api/sites/{site_id}/quality", headers=headers(tokens[1]))).status_code == 404
            response = await http.get(f"/api/admin/sites/{site_id}", headers=headers(tokens[2]))
            assert response.status_code == 200 and response.json()["quality"]["pages_reviewed"] == 3
            backup = await http.post("/internal/backups/register", headers={"X-Provisioner-Token": platform.PROVISIONER_TOKEN},
                                     json={"site_id": site_id, "filename": f"{site_id}-20270101T120000Z-12345678.wps1",
                                           "source": "pre_ai", "size_bytes": 1})
            assert backup.status_code == 200, backup.text
            async with platform.Session() as session:
                job = platform.Job(site_id=site_id, kind="restore", status="running", payload="{}")
                session.add(job)
                await session.commit()
                job_id = job.id
            restored = await http.post("/internal/jobs/result", headers={"X-Provisioner-Token": platform.PROVISIONER_TOKEN},
                                       json={"job_id": job_id, "status": "done"})
            assert restored.status_code == 200, restored.text
            assert (await http.get(f"/api/sites/{site_id}/quality", headers=headers(tokens[0]))).json() is None
            print("quality_report_owner_admin_isolation_and_restore_invalidation", True)
    finally:
        async with platform.Session() as session:
            await session.execute(delete(platform.AuditEvent).where(platform.AuditEvent.target_site_id == site_id))
            await session.execute(delete(platform.QualityReview).where(platform.QualityReview.site_id == site_id))
            await session.execute(delete(platform.BackupRecord).where(platform.BackupRecord.site_id == site_id))
            await session.execute(delete(platform.Job).where(platform.Job.site_id == site_id))
            await session.execute(delete(platform.Event).where(platform.Event.site_id == site_id))
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id.in_(user_ids)))
            await session.execute(delete(platform.Site).where(platform.Site.id == site_id))
            await session.execute(delete(platform.User).where(platform.User.id.in_(user_ids)))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
