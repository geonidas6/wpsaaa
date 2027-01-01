"""Verify a disposable new tenant starts clean and its private preview works."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import provisioner


def container_python(source):
    result = subprocess.run(["docker", "compose", "--env-file", "/etc/wpsass/platform.env", "-p", "wpsass", "exec", "-T", "web", "python", "-"],
                            input=source, text=True, capture_output=True, timeout=30, check=True)
    return result.stdout.strip()


fixture = json.loads(container_python('''
import asyncio,json,secrets
from app.main import Session,Site,User
async def run():
    suffix=secrets.token_hex(5)
    async with Session() as session:
        user=User(email=f"quality-probe-{suffix}@example.invalid",password_hash="test")
        session.add(user);await session.flush()
        site=Site(user_id=user.id,name="Quality probe",slug=f"quality-probe-{suffix}",description="Site de recette",status="reserved")
        session.add(site);await session.commit()
        print(json.dumps({"site_id":site.id,"user_id":user.id,"slug":site.slug,"email":user.email}))
asyncio.run(run())
'''))
site_id = fixture["site_id"]
try:
    site = {"id": site_id, "slug": fixture["slug"], "url": f"https://{fixture['slug']}.it-sefako.com",
            "name": "Quality probe", "language": "fr_FR", "description": "Site de recette"}
    provisioner.provision({"site": site, "owner_email": fixture["email"]})
    active = provisioner.wp(site_id, ["option", "get", "template"]).strip()
    assert active == "hello-elementor", active
    result = provisioner.wp(site_id, ["eval", "$p=get_page_by_path('sample-page');echo $p?'present':'absent';"])
    assert result.strip() == "absent", result
    agent_dir = provisioner.ROOT / "agents" / site_id
    agent_dir.mkdir(parents=True, exist_ok=True)
    os.chown(agent_dir, 10001, 10001)
    shutil.copyfile(Path(__file__).resolve().parents[1] / "host" / "site_tool.py", agent_dir / "site_tool.py")
    os.chown(agent_dir / "site_tool.py", 10001, 10001)
    (agent_dir / "accueil.json").write_text(json.dumps({"content": [
        {"id": "abcdef01", "elType": "container", "settings": {}, "elements": [
            {"id": "abcdef02", "elType": "widget", "widgetType": "heading", "settings": {"title": "Bienvenue sur notre site"}, "elements": []}
        ]}
    ]}))
    provisioner.elementor_page(site_id, "accueil", "Accueil", "accueil.json")
    provisioner.ensure_site_navigation(site_id)
    report = provisioner.review_site(site_id, agent_dir)
    assert report["pages"] and report["pages"][0]["status"] == 200, report["issues"]
    assert all("Aperçu privé" not in page["title"] for page in report["pages"]), report["issues"]
    print("fresh_tenant_hello_clean_menu_private_review", True, "reviewed", len(report["pages"]))
finally:
    provisioner.destroy_site(site_id, [])
    container_python(f'''
import asyncio
from sqlalchemy import delete
from app.main import Session,User,Site,Event,Message,Job,AuditEvent
async def run():
    async with Session() as session:
        await session.execute(delete(Event).where(Event.site_id=={json.dumps(site_id)}))
        await session.execute(delete(Message).where(Message.site_id=={json.dumps(site_id)}))
        await session.execute(delete(Job).where(Job.site_id=={json.dumps(site_id)}))
        await session.execute(delete(AuditEvent).where(AuditEvent.target_site_id=={json.dumps(site_id)}))
        await session.execute(delete(Site).where(Site.id=={json.dumps(site_id)}))
        await session.execute(delete(User).where(User.id=={json.dumps(fixture['user_id'])}))
        await session.commit()
asyncio.run(run())
''')
