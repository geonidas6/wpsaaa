"""Exercise backup authorization and deletion on a disposable DB-only site."""
import asyncio
import secrets
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete, select

from app import main as platform


async def run():
    owner_token = secrets.token_urlsafe(32)
    stranger_token = secrets.token_urlsafe(32)
    site_id = owner_id = stranger_id = None
    completed = False
    async with platform.Session() as session:
        owner = platform.User(email=f"owner-{secrets.token_hex(8)}@example.org", password_hash=platform.hash_password(secrets.token_urlsafe(24)), trial_ends_at=platform.now() + timedelta(days=7))
        stranger = platform.User(email=f"stranger-{secrets.token_hex(8)}@example.org", password_hash=platform.hash_password(secrets.token_urlsafe(24)), trial_ends_at=platform.now() + timedelta(days=7))
        session.add_all([owner, stranger])
        await session.flush()
        owner_id, stranger_id = owner.id, stranger.id
        site = platform.Site(user_id=owner.id, name="Recette suppression isolée", slug=f"site-management-{secrets.token_hex(6)}",
            description="Site temporaire sans ressource WordPress.", status="updating")
        session.add(site)
        await session.flush()
        site_id = site.id
        session.add_all([
            platform.LoginSession(user_id=owner.id, token_hash=platform.token_hash(owner_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=stranger.id, token_hash=platform.token_hash(stranger_token), expires_at=platform.now() + timedelta(minutes=10)),
        ])
        await session.commit()
    try:
        transport = httpx.ASGITransport(app=platform.app)
        async with httpx.AsyncClient(transport=transport, base_url=platform.PUBLIC_URL) as client:
            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}

            assert (await client.get(f"/api/sites/{site_id}/backups", headers=headers(stranger_token))).status_code == 404
            response = await client.post(f"/api/sites/{site_id}/backups", headers=headers(owner_token))
            assert response.status_code == 409, response.text
            machine = {"X-Provisioner-Token": platform.PROVISIONER_TOKEN}
            response = await client.post(f"/internal/sites/{site_id}/schedule-backup", headers=machine)
            assert response.status_code == 200 and not response.json()["queued"], response.text
            limit = (await client.post("/internal/backups/policy", headers=machine)).json()["max_backups_per_site"]
            for index in range(limit + 1):
                stamp = (platform.now() - timedelta(days=index)).strftime("%Y%m%dT%H%M%SZ")
                if index == 0:
                    actual_filename = f"{site_id}-{stamp}.wps1"
                response = await client.post("/internal/backups/register", headers=machine, json={
                    "site_id": site_id, "filename": f"{site_id}-{stamp}.wps1", "source": "imported", "size_bytes": 100})
                assert response.status_code == 200, response.text
            async with platform.Session() as session:
                count = await session.scalar(select(platform.func.count(platform.BackupRecord.id)).where(
                    platform.BackupRecord.site_id == site_id, platform.BackupRecord.status == "available"))
                assert count == limit
                backup = await session.scalar(select(platform.BackupRecord).where(platform.BackupRecord.filename == actual_filename))
                backup_id = backup.id
                site = await session.get(platform.Site, site_id)
                site.status = "stopped"
                await session.commit()
            archive = Path("/host-backups") / actual_filename
            assert archive.parent.is_dir(), "Mount /var/lib/wpsass/backups at /host-backups"
            archive.write_bytes(b"disposable backup deletion probe")
            assert (await client.request("DELETE", f"/api/sites/{site_id}/backups/{backup_id}", headers=headers(stranger_token))).status_code == 404
            response = await client.request("DELETE", f"/api/sites/{site_id}/backups/{backup_id}", headers=headers(owner_token))
            assert response.status_code == 202, response.text
            for _ in range(25):
                await asyncio.sleep(1)
                async with platform.Session() as session:
                    record = await session.get(platform.BackupRecord, backup_id)
                    site = await session.get(platform.Site, site_id)
                if record is None and not archive.exists() and site.status == "stopped":
                    break
            assert record is None and not archive.exists() and site.status == "stopped"
            async with platform.Session() as session:
                row = await session.get(platform.Site, site_id)
                row.status = "published"
                await session.commit()
            response = await client.request("DELETE", f"/api/sites/{site_id}", headers=headers(owner_token), json={"confirm_name": "mauvais nom"})
            assert response.status_code == 422
            response = await client.request("DELETE", f"/api/sites/{site_id}", headers=headers(owner_token), json={"confirm_name": "Recette suppression isolée"})
            assert response.status_code == 202, response.text
            for _ in range(25):
                await asyncio.sleep(1)
                async with platform.Session() as session:
                    state = await session.get(platform.Site, site_id)
                if state is None:
                    break
            assert state is None, state
            assert (await client.get(f"/api/sites/{site_id}", headers=headers(owner_token))).status_code == 404
            assert all(row["id"] != site_id for row in (await client.get("/api/sites", headers=headers(owner_token))).json())
            completed = True
        print("backup_blocked_during_ai", True, "cross_account_isolation", True, "retention_limit", True, "backup_file_and_record_deleted_while_stopped", True, "site_deletion", True)
    finally:
        if not completed:
            print("Disposable site retained for incident inspection")
            raise RuntimeError("Disposable site deletion did not complete")
        async with platform.Session() as session:
            if site_id:
                await session.execute(delete(platform.BackupRecord).where(platform.BackupRecord.site_id == site_id))
                await session.execute(delete(platform.Message).where(platform.Message.site_id == site_id))
                await session.execute(delete(platform.Event).where(platform.Event.site_id == site_id))
                await session.execute(delete(platform.Job).where(platform.Job.site_id == site_id))
                await session.execute(delete(platform.AuditEvent).where(platform.AuditEvent.target_site_id == site_id))
                await session.execute(delete(platform.Site).where(platform.Site.id == site_id))
            for user_id in (owner_id, stranger_id):
                if user_id:
                    await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id == user_id))
                    await session.execute(delete(platform.User).where(platform.User.id == user_id))
            await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
