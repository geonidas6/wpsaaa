"""Restore a disposable WordPress tenant; never touch an existing customer site."""
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from backup import backup, restore  # noqa: E402
from provisioner import compose, create_compose, env_values_site, tenant_dir, wp  # noqa: E402


site_id = str(uuid.uuid4())
site = {"id": site_id, "slug": f"wpsass-restore-probe-{site_id[:8]}",
        "url": f"https://wpsass-restore-probe-{site_id[:8]}.it-sefako.com",
        "name": "Recette restauration", "language": "fr_FR"}
archive = None
try:
    create_compose(site, "restore-probe@example.org")
    compose(site_id, ["up", "-d", "db", "wordpress"], timeout=600)
    for _ in range(30):
        try:
            wp(site_id, ["core", "version"], timeout=45)
            break
        except RuntimeError:
            time.sleep(2)
    else:
        raise RuntimeError("WordPress did not start")
    for attempt in range(20):
        try:
            wp(site_id, ["core", "install", f"--url={site['url']}", "--title=Recette restauration",
                "--admin_user=siteowner", "--admin_email=restore-probe@example.org", "--skip-email",
                "--prompt=admin_password"], input_text=env_values_site(site_id)["ADMIN_PASSWORD"] + "\n", timeout=120)
            break
        except RuntimeError:
            if attempt == 19:
                raise
            time.sleep(2)
    post_id = wp(site_id, ["post", "create", "--post_type=page", "--post_title=Test restauration",
        "--post_content=Contenu original", "--post_status=publish", "--porcelain"], timeout=90).strip().splitlines()[-1]
    assert wp(site_id, ["post", "get", post_id, "--field=post_content"]).strip() == "Contenu original"
    archive = backup(site_id)
    wp(site_id, ["post", "update", post_id, "--post_content=Contenu modifie"], timeout=90)
    assert wp(site_id, ["post", "get", post_id, "--field=post_content"]).strip() == "Contenu modifie"
    restore(site_id, archive.name)
    assert wp(site_id, ["post", "get", post_id, "--field=post_content"]).strip() == "Contenu original"
    print("isolated_restore", True, "archive_verified", True, "content_recovered", True)
finally:
    try:
        if (tenant_dir(site_id) / "compose.yaml").exists():
            compose(site_id, ["down", "-v", "--remove-orphans"], timeout=600)
    finally:
        if archive:
            archive.unlink(missing_ok=True)
        shutil.rmtree(tenant_dir(site_id), ignore_errors=True)
