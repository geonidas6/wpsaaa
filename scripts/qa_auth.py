"""Check account recovery and reset forms in the published interface."""
import subprocess


script = '''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width in [1440, 390, 320]:
        page = browser.new_page(viewport={"width": width, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("https://wpsass.it-sefako.com", wait_until="domcontentloaded")
        page.locator("[data-action=start]").first.click()
        page.locator("#authView:not([hidden])").wait_for()
        page.locator("#authSwitch button").click()
        page.locator("#authHelp").click()
        assert page.locator("#authTitle").inner_text() == "Retrouver votre compte"
        assert page.locator("#authPasswordLabel").is_hidden()
        page.locator("#authSwitch button").click()
        assert page.locator("#authHelp").is_visible()
        page.goto("https://wpsass.it-sefako.com/#reset=fake-token-with-enough-characters-1234567890", wait_until="domcontentloaded")
        page.reload(wait_until="domcontentloaded")
        page.locator("#authView:not([hidden])").wait_for()
        assert page.locator("#authTitle").inner_text() == "Nouveau mot de passe"
        assert page.locator("#authEmailLabel").is_hidden()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert not errors, errors
        print("auth_layout", width, "ok")
        page.close()
    browser.close()
'''
command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1200:])
