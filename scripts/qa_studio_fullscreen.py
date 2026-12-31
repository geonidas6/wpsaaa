"""Check the production studio viewport and attachment composer at desktop/mobile sizes."""
import hashlib
import json
import secrets
import subprocess
import uuid


base = "https://wpsass.it-sefako.com"
database = ["docker", "compose", "--env-file", "/etc/wpsass/platform.env", "-p", "wpsass", "exec", "-T", "db", "psql", "-U", "wpsass", "-d", "wpsass", "-Atc"]
site_id, owner_id = subprocess.check_output(database + ["select id,user_id from sites where slug='iramis' and status='published'"], text=True).strip().split("|")
token = secrets.token_urlsafe(32)
session_id = str(uuid.uuid4())
subprocess.run(database + [f"insert into login_sessions(id,user_id,token_hash,expires_at) values ('{session_id}','{owner_id}','{hashlib.sha256(token.encode()).hexdigest()}',now()+interval '10 minutes')"], check=True, stdout=subprocess.DEVNULL)
browser_script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, height, label in [(1440, 900, "desktop"), (390, 844, "mobile"), (320, 740, "small-mobile")]:
        context = browser.new_context(viewport={{"width": width, "height": height}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        page.goto({json.dumps(base)}, wait_until="domcontentloaded")
        page.locator('.site-card[data-site-id="{site_id}"]').click()
        page.locator("#studioView:not([hidden])").wait_for()
        page.wait_for_timeout(1200)
        assert page.evaluate("document.body.classList.contains('studio-mode')")
        assert not page.locator(".topbar").is_visible()
        studio = page.locator("#studioView").bounding_box()
        iframe = page.locator("#siteFrame").bounding_box()
        assert studio and abs(studio["y"]) < 2 and abs(studio["height"] - height) < 2, studio
        assert iframe and iframe["height"] >= height - 2, iframe
        assert page.evaluate("document.documentElement.scrollWidth") <= width + 1
        page.screenshot(path=f"/shots/fullscreen-{{label}}-closed.png")
        page.locator("#assistantToggle").click()
        assert page.locator("#assistantToggle").get_attribute("aria-expanded") == "true"
        page.locator("#chatDrawer").wait_for(state="visible")
        page.wait_for_timeout(400)
        drawer = page.locator("#chatDrawer").bounding_box()
        assert drawer and abs(drawer["y"] + drawer["height"] - height) < 2, drawer
        page.locator("#chatFileInput").set_input_files({{"name": "cahier-des-charges.docx", "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "buffer": b"recette"}})
        assert "cahier-des-charges.docx" in page.locator("#attachmentDrafts").inner_text()
        page.screenshot(path=f"/shots/fullscreen-{{label}}-open.png")
        page.locator(".studio-site-actions summary").click()
        assert page.locator("#studioManage").is_visible()
        page.locator(".studio-site-actions summary").click()
        page.locator("#closeAssistant").click()
        assert page.locator("#assistantToggle").get_attribute("aria-expanded") == "false"
        print("studio", label, "fullscreen", True, "drawer", True, "attachment_draft", True)
        context.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "-v", "/tmp/wpsass-shots:/shots", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
try:
    result = subprocess.run(command, input=browser_script, text=True, capture_output=True, timeout=180)
    print(result.stdout.strip())
    if result.returncode:
        raise SystemExit(result.stderr[-1200:])
finally:
    subprocess.run(database + [f"delete from login_sessions where id='{session_id}'"], check=True, stdout=subprocess.DEVNULL)
