"""Capture the real authenticated studio without writing credentials to disk."""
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
browser_script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, height, label in [(1440, 900, "desktop"), (390, 844, "mobile"), (320, 740, "small-mobile")]:
        context = browser.new_context(viewport={{"width": width, "height": height}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        page.goto({json.dumps(base)}, wait_until="domcontentloaded")
        page.locator(".site-card").first.click()
        page.locator("#studioView:not([hidden])").wait_for()
        page.wait_for_timeout(3000)
        scroll_width = page.evaluate("document.documentElement.scrollWidth")
        print("layout_width", label, scroll_width, "viewport", width)
        page.locator("#showCredentials").click()
        page.locator("#credentialsDialog[open]").wait_for()
        assert page.locator("#credentialPassword").get_attribute("type") == "password"
        assert page.locator("#credentialPassword").input_value()
        page.screenshot(path=f"/shots/studio-{{label}}-credentials.png")
        page.locator("#closeCredentials").click()
        page.locator("#credentialsDialog[open]").wait_for(state="hidden")
        page.wait_for_function("document.getElementById('credentialPassword').value === ''")
        if label == "desktop":
            page.frame_locator("#siteFrame").locator("body").screenshot(path="/shots/studio-iframe-body.png")
        page.screenshot(path=f"/shots/studio-{{label}}-closed.png")
        page.locator("#assistantToggle").click()
        page.wait_for_timeout(400)
        page.screenshot(path=f"/shots/studio-{{label}}-open.png")
        text = page.frame_locator("#siteFrame").locator("body").inner_text()
        print(label, page.locator("#assistantToggle").get_attribute("aria-expanded"), page.locator("#studioLayout").evaluate("node => node.getBoundingClientRect().width"), "preview_text", text[:220].replace("\\n", " "))
        context.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "-v", "/tmp/wpsass-shots:/shots", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=browser_script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
