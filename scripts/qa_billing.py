"""Check the live customer billing screen at desktop and mobile widths."""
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
script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, label in [(1440, "desktop"), (390, "mobile"), (320, "small-mobile")]:
        context = browser.new_context(viewport={{"width": width, "height": 844}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto({json.dumps(base)}, wait_until="domcontentloaded")
        page.locator("#dashboardView:not([hidden])").wait_for()
        assert "Essai gratuit" in page.locator("#trialBanner").inner_text()
        if width < 700:
            page.locator("#accountMenuButton").click()
        page.locator("[data-action=billing]").click()
        page.locator("#billingView:not([hidden])").wait_for()
        page.wait_for_function("document.getElementById('billingStatus').textContent !== 'Chargement…'")
        assert "Essai gratuit" in page.locator("#billingStatus").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert not errors, errors
        page.screenshot(path=f"/shots/billing-{{label}}.png")
        print("billing_layout", label, "ok")
        context.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "-v", "/tmp/wpsass-shots:/shots", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
