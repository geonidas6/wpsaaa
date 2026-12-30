"""Check the live backup management and studio controls without mutating a site."""
import http.cookiejar
import json
import subprocess
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
request = urllib.request.Request(base + "/api/auth/login", data=json.dumps({"email": account["email"], "password": account["password"]}).encode(), headers={"Content-Type": "application/json", "Origin": base})
client.open(request, timeout=15).close()
token = next(cookie.value for cookie in jar if cookie.name == "wpsass_session")
site_ids = [site["id"] for site in json.load(client.open(base + "/api/sites", timeout=15))]
backup_site_id = next((site_id for site_id in site_ids if json.load(client.open(base + f"/api/sites/{site_id}/backups", timeout=15))["backups"]), None)
assert backup_site_id, "Aucun site de recette avec sauvegarde disponible"
script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width in [1440, 390, 320]:
        context = browser.new_context(viewport={{"width": width, "height": 850}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto({json.dumps(base)}, wait_until="domcontentloaded")
        page.locator(".site-card").first.wait_for()
        page.locator(".site-card .site-delete-link").first.click()
        page.locator("#backupActionDialog[open]").wait_for()
        assert "Supprimer ce site" in page.locator("#backupActionTitle").inner_text()
        page.locator("#closeBackupAction").click()
        page.locator('[data-site-id={json.dumps(backup_site_id)}] .site-manage-link').click()
        page.locator("#siteManageView:not([hidden])").wait_for()
        page.locator(".backup-row").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.locator(".backup-row-actions button").first.click()
        page.locator("#backupActionDialog[open]").wait_for()
        page.locator("#closeBackupAction").click()
        page.locator("#backupActionDialog[open]").wait_for(state="hidden")
        page.locator(".backup-row-actions button").nth(1).click()
        page.locator("#backupActionDialog[open]").wait_for()
        assert "Supprimer cette sauvegarde" in page.locator("#backupActionTitle").inner_text()
        page.locator("#closeBackupAction").click()
        page.locator("#manageDelete").click()
        page.locator("#backupActionDialog[open]").wait_for()
        page.locator("#closeBackupAction").click()
        page.locator("#manageOpenStudio").click()
        page.locator("#studioView:not([hidden])").wait_for()
        assert page.locator("#studioBackup").is_visible()
        if width == 1440:
            def intercept(route):
                if route.request.method == "POST":
                    route.fulfill(status=202, content_type="application/json", body='{{"queued":true}}')
                else:
                    route.continue_()
            page.route("**/api/sites/*/backups", intercept)
            page.locator("#studioBackup").click()
            assert "is-saving" in page.locator("#studioBackup").get_attribute("class")
        assert not errors, errors
        print("backup_layout", width, "ok")
        context.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
