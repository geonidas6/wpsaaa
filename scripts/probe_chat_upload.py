"""Exercise private chat files from customer upload to the site-scoped runner."""
import asyncio
import hashlib
import io
import json
import secrets
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete

from app import main as platform
import provisioner


def sample_docx() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Cahier des charges du site</w:t></w:r></w:p></w:body></w:document>')
    return output.getvalue()


async def run():
    suffix = secrets.token_hex(5)
    owner_token, other_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    file_id = None
    async with platform.Session() as session:
        owner = platform.User(email=f"upload-{suffix}@example.invalid", password_hash="test", trial_ends_at=platform.now() + timedelta(days=7))
        other = platform.User(email=f"other-upload-{suffix}@example.invalid", password_hash="test", trial_ends_at=platform.now() + timedelta(days=7))
        session.add_all([owner, other])
        await session.flush()
        owner_id, other_id = owner.id, other.id
        site = platform.Site(user_id=owner_id, name="Recette fichiers", slug=f"upload-probe-{suffix}", description="Site de recette")
        session.add(site)
        await session.flush()
        site_id = site.id
        session.add_all([
            platform.LoginSession(user_id=owner_id, token_hash=platform.token_hash(owner_token), expires_at=platform.now() + timedelta(minutes=10)),
            platform.LoginSession(user_id=other_id, token_hash=platform.token_hash(other_token), expires_at=platform.now() + timedelta(minutes=10)),
        ])
        await session.commit()
    try:
        data = sample_docx()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app), base_url=platform.PUBLIC_URL) as client:
            def headers(token):
                return {"Origin": platform.PUBLIC_URL, "Cookie": f"wpsass_session={token}"}
            oversized = await client.post(f"/api/sites/{site_id}/uploads", headers={**headers(owner_token), "Content-Length": str(22 * 1024 * 1024)}, content=b"x")
            assert oversized.status_code == 413
            response = await client.post(f"/api/sites/{site_id}/uploads", headers=headers(other_token), files={"file": ("brief.docx", data)})
            assert response.status_code == 404, response.text
            response = await client.post(f"/api/sites/{site_id}/uploads", headers=headers(owner_token), files={"file": ("brief.docx", data)})
            assert response.status_code == 201, response.text
            file_id = response.json()["id"]
            assert (platform.UPLOAD_DIR / file_id).read_bytes() == data
            response = await client.get(f"/internal/uploads/{file_id}", params={"site_id": site_id})
            assert response.status_code == 403
            response = await client.get(f"/internal/uploads/{file_id}", params={"site_id": site_id}, headers={"X-Provisioner-Token": platform.PROVISIONER_TOKEN})
            assert response.status_code == 200 and response.content == data
            response = await client.post(f"/api/sites/{site_id}/messages", headers=headers(owner_token),
                json={"content": "Crée le site selon mon document.", "attachments": [file_id]})
            assert response.status_code == 200, response.text
            response = await client.get(f"/api/sites/{site_id}/messages", headers=headers(owner_token))
            assert response.json()[0]["attachments"][0]["name"] == "brief.docx"
            async with platform.Session() as session:
                item = await session.get(platform.Attachment, file_id)
                metadata = {"id": item.id, "name": item.filename, "mime": item.mime, "size": item.size_bytes, "sha256": item.sha256}
            provisioner.env_values = lambda: {"WPSASS_PROVISIONER_TOKEN": platform.PROVISIONER_TOKEN}
            with tempfile.TemporaryDirectory() as temporary:
                prepared = provisioner.prepare_attachments(site_id, [metadata], Path(temporary))
                assert len(prepared) == 1
                assert hashlib.sha256((Path(temporary) / "uploads" / Path(prepared[0]["path"]).name).read_bytes()).hexdigest() == item.sha256
                assert provisioner.prepare_attachments(site_id, [metadata], Path(temporary)) == prepared
        print("private_upload", True, "message_attachment", True, "runner_transfer", True, "reuse", True)
    finally:
        async with platform.Session() as session:
            site = await session.get(platform.Site, site_id)
            if site:
                await platform.purge_site_data(site, session)
            await session.execute(delete(platform.LoginSession).where(platform.LoginSession.user_id.in_([owner_id, other_id])))
            await session.execute(delete(platform.User).where(platform.User.id.in_([owner_id, other_id])))
            await session.commit()
        if file_id:
            assert not (platform.UPLOAD_DIR / file_id).exists()


if __name__ == "__main__":
    asyncio.run(run())
