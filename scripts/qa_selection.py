"""Exercise Elementor selection across the real cross-origin preview without sending an edit."""
import http.cookiejar
import json
import subprocess
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
request = urllib.request.Request(base + "/api/auth/login", data=json.dumps({
    "email": account["email"], "password": account["password"]}).encode(),
    headers={"Content-Type": "application/json", "Origin": base})
client.open(request, timeout=15).close()
token = next(cookie.value for cookie in jar if cookie.name == "wpsass_session")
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
        page.locator(".site-card").first.click()
        page.locator("#studioView:not([hidden])").wait_for()
        page.locator("#selectElement:not([disabled])").wait_for(timeout=30000)
        page.locator("#selectElement").click()
        heading = page.frame_locator("#siteFrame").locator("#mag .hero h1")
        heading.hover(timeout=15000)
        heading_rect = heading.bounding_box()
        outline_rect = page.frame_locator("#siteFrame").locator("[data-wpsass-select-outline]").bounding_box()
        assert heading_rect and outline_rect and abs(heading_rect["width"] - outline_rect["width"]) < 5
        assert heading_rect["height"] < 0.6 * 850
        heading.click()
        page.locator("#selectionDrafts:not([hidden]) .selection-card textarea").first.wait_for()
        target = page.evaluate("selections[0]")
        assert target["tag"] == "h1", target
        assert page.frame_locator("#siteFrame").locator(target["selector"]).evaluate("element => element.tagName") == "H1"
        assert page.locator("#chatDrawer").get_attribute("aria-hidden") == "false"
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.locator("#selectionDrafts .selection-card textarea").first.fill("Changer la couleur de ce bloc en vert.")
        assert page.locator("#selectionDrafts .selection-card textarea").first.input_value().startswith("Changer")
        if width == 1440:
            page.locator("#closeAssistant").click()
            page.locator("#selectElement").click()
            paragraph = page.frame_locator("#siteFrame").locator("#mag .hero p")
            paragraph.click()
            page.locator("#selectionDrafts .selection-card").nth(1).wait_for()
            second = page.evaluate("selections[1]")
            assert second["tag"] == "p", second
            assert page.frame_locator("#siteFrame").locator(second["selector"]).evaluate("element => element.tagName") == "P"
        if width == 1440 and page.locator(".site-card").count() > 1:
            page.locator("#studioView .back").click()
            page.locator(".site-card").nth(1).click()
            page.locator("#selectElement:not([disabled])").wait_for(timeout=30000)
            page.locator("#selectElement").click()
            page.frame_locator("#siteFrame").locator("h1, h2, p").first.click(timeout=15000)
            page.locator("#selectionDrafts:not([hidden]) .selection-card textarea").first.wait_for()
            assert page.evaluate("selections[0].tag") in ["h1", "h2", "p"]
            print("private_preview_selection ok")
        assert not errors, errors
        print("selection_layout", width, "ok")
        context.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
