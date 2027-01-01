"""Verify a disposable new tenant starts clean and its private preview works."""
import json
import os
import shutil
import struct
import subprocess
import sys
import zlib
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
    theme = agent_dir / "themes" / "quality-child"
    theme.mkdir(parents=True)
    (theme / "style.css").write_text("/*\nTheme Name: Quality Child\nTemplate: hello-elementor\n*/\nh1{color:#1f705a}\n")
    (theme / "interactions.js").write_text("document.documentElement.dataset.quality = '1';\n")
    (theme / "functions.php").write_text("<?php add_action('wp_enqueue_scripts', function(){ wp_enqueue_style('quality-child', get_stylesheet_directory_uri().'/style.css', [], '1'); wp_enqueue_script('quality-child', get_stylesheet_directory_uri().'/interactions.js', [], '1', true); });\n")
    provisioner.deploy_site_package(site_id, "theme", ["quality-child"])
    provisioner.wp(site_id, ["theme", "activate", "quality-child"])
    (agent_dir / "accueil.json").write_text(json.dumps({"content": [
        {"id": "abcdef01", "elType": "container", "settings": {}, "elements": [
            {"id": "abcdef02", "elType": "widget", "widgetType": "heading", "settings": {"title": "Bienvenue sur notre site", "header_size": "h1"}, "elements": []}
        ]}
    ]}))
    provisioner.elementor_page(site_id, "accueil", "Accueil", "accueil.json")
    assets = agent_dir / "assets"
    assets.mkdir()
    raw = b"".join(b"\0" + bytes((31, 112, 90)) * 96 for _ in range(96))
    def png_chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    (assets / "original.png").write_bytes(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 96, 96, 8, 2, 0, 0, 0)) + png_chunk(b"IDAT", zlib.compress(raw)) + png_chunk(b"IEND", b""))
    (assets / "original.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96"><rect width="96" height="96" fill="#1f705a"/></svg>')
    (assets / "manifest.json").write_text(json.dumps({"assets": {"original.png": {"origin": "original", "source": "original.svg", "description": "Illustration de recette vert foncé"}, "invalid.png": {"origin": "original", "source": "original.svg", "description": "Fichier volontairement invalide"}}}))
    for path in assets.iterdir():
        os.chown(path, 10001, 10001)
    os.chown(assets, 10001, 10001)
    def agent_tool(*args):
        env = {**os.environ, "WPSASS_SITE_TOKEN": provisioner.env_values_site(site_id)["SITE_TOKEN"]}
        return subprocess.run(["docker", "run", "--rm", "--network", "wpsass-site-" + site_id[:12] + "_private",
                               "--user", "10001:10001", "-v", f"{agent_dir}:/work", "-v", f"{provisioner.SOCKET}:/run/wpsass/tools.sock",
                               "-e", f"WPSASS_SITE_ID={site_id}", "-e", "WPSASS_SITE_TOKEN", "wpsass-agent:local",
                               "python3", "/work/site_tool.py", *args], env=env, text=True, capture_output=True, timeout=180)
    result = agent_tool("asset", "original.png", "Illustration de recette")
    assert result.returncode == 0, result.stdout[-300:]
    image_id = result.stdout.strip()
    assert image_id.isdigit()
    assert provisioner.wp(site_id, ["post", "meta", "get", image_id, "_wpsass_asset_origin"]).strip() == "ai_original"
    assert provisioner.wp(site_id, ["post", "meta", "get", image_id, "_wp_attachment_image_alt"]).strip() == "Illustration de recette vert foncé"
    media_url = provisioner.wp(site_id, ["eval", f"echo wp_get_attachment_url({image_id});"]).strip()
    (agent_dir / "image-test.json").write_text(json.dumps({"content": [
        {"id": "abcdef01", "elType": "container", "settings": {}, "elements": [
            {"id": "abcdef02", "elType": "widget", "widgetType": "heading", "settings": {"title": "Bienvenue sur notre site", "header_size": "h1"}, "elements": []},
            {"id": "abcdef03", "elType": "widget", "widgetType": "image", "settings": {"image": {"id": int(image_id), "url": ""}}, "elements": []}
        ]}
    ]}))
    provisioner.elementor_page(site_id, "accueil", "Accueil", "image-test.json")
    home_id = provisioner.wp(site_id, ["option", "get", "page_on_front"]).strip()
    saved = json.loads(provisioner.wp(site_id, ["post", "meta", "get", home_id, "_elementor_data"]))
    assert saved[0]["elements"][1]["settings"]["image"]["url"] == media_url
    (assets / "invalid.png").write_bytes(b"not an image")
    os.chown(assets / "invalid.png", 10001, 10001)
    assert agent_tool("asset", "invalid.png").returncode != 0, "Non-image accepted"
    source_url = "https://www.python.org/static/img/python-logo.png"
    (provisioner.tenant_dir(site_id) / "source-inventory.json").write_text(json.dumps({
        "importable_media": [{"id": 1, "url": source_url, "kind": "logo", "alt": "Logo de la source de recette"}]}))
    imported = agent_tool("reference-media", "1", "Logo de recette")
    assert imported.returncode == 0, imported.stdout[-300:]
    assert imported.stdout.strip().isdigit()
    assert provisioner.wp(site_id, ["post", "meta", "get", imported.stdout.strip(), "_wpsass_asset_origin"]).strip() == "reference_source"
    assert provisioner.wp(site_id, ["post", "meta", "get", imported.stdout.strip(), "_wpsass_asset_source_url"]).strip() == source_url
    assert agent_tool("reference-media", "2").returncode != 0, "Unlisted source image accepted"
    provisioner.ensure_site_navigation(site_id)
    report = provisioner.review_site(site_id, agent_dir)
    assert report["pages"] and report["pages"][0]["status"] == 200, report["issues"]
    assert all("Aperçu privé" not in page["title"] for page in report["pages"]), report["issues"]
    assert any("quality-child/style.css" in item for item in report["pages"][0]["loadedStyles"]), report["issues"]
    assert any("quality-child/interactions.js" in item for item in report["pages"][0]["loadedScripts"]), report["issues"]
    print("fresh_tenant_hello_asset_menu_private_review", True, "reviewed", len(report["pages"]))
finally:
    provisioner.destroy_site(site_id, [])
    container_python(f'''
import asyncio
from sqlalchemy import delete
from app.main import Session,User,Site,Event,Message,Job,AuditEvent,QualityReview
async def run():
    async with Session() as session:
        await session.execute(delete(Event).where(Event.site_id=={json.dumps(site_id)}))
        await session.execute(delete(Message).where(Message.site_id=={json.dumps(site_id)}))
        await session.execute(delete(Job).where(Job.site_id=={json.dumps(site_id)}))
        await session.execute(delete(AuditEvent).where(AuditEvent.target_site_id=={json.dumps(site_id)}))
        await session.execute(delete(QualityReview).where(QualityReview.site_id=={json.dumps(site_id)}))
        await session.execute(delete(Site).where(Site.id=={json.dumps(site_id)}))
        await session.execute(delete(User).where(User.id=={json.dumps(fixture['user_id'])}))
        await session.commit()
asyncio.run(run())
''')
