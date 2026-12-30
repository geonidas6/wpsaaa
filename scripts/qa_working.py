"""Check that queued/running Codex work is visible in chat and preview."""
import http.cookiejar
import json
import subprocess
import urllib.request
from pathlib import Path

base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
client.open(urllib.request.Request(base + "/api/auth/login", data=json.dumps({
    "email": account["email"], "password": account["password"]}).encode(),
    headers={"Content-Type": "application/json", "Origin": base}), timeout=15).close()
token = next(cookie.value for cookie in jar if cookie.name == "wpsass_session")
script = f'''
import json, re
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width in [1440, 390, 320]:
        context = browser.new_context(viewport={{"width": width, "height": 850}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        def working_route(route):
            try:
                if route.request.method == "GET" and re.search(r"/api/sites/[0-9a-f-]{{36}}$", route.request.url):
                    response = route.fetch()
                    data = response.json()
                    data["active_job"] = {{"kind": "build", "status": "running"}}
                    data["stage"] = "L’IA configure WooCommerce"
                    route.fulfill(response=response, body=json.dumps(data))
                else:
                    route.continue_()
            except Exception:
                pass
        page.route("**/api/sites/*", working_route)
        page.goto({json.dumps(base)}, wait_until="domcontentloaded")
        page.locator(".site-card").first.click()
        page.locator("#studioView:not([hidden])").wait_for()
        page.locator("#assistantToggle").click()
        page.locator("#assistantProgress").wait_for(state="visible")
        assert page.evaluate("() => !document.getElementById('previewWorking').hidden && document.getElementById('previewWorking').getBoundingClientRect().width > 0")
        assert page.locator("#assistantProgressText").inner_text() == "L’IA configure WooCommerce"
        assert page.locator("#previewWorkingText").inner_text() == "L’IA configure WooCommerce"
        heading = page.frame_locator("#siteFrame").locator("#articles h2")
        heading.wait_for(timeout=15000)
        assert heading.evaluate("element => getComputedStyle(element).color") == "rgb(191, 24, 24)"
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        print("working_layout", width, "ok")
        context.close()
    browser.close()
'''
result = subprocess.run(["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"],
    input=script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
