"""Check the live admin billing screen with a temporary audited admin session."""
import json
import subprocess


def container_python(source):
    result = subprocess.run(["docker", "compose", "--env-file", "/etc/wpsass/platform.env", "exec", "-T", "web", "python", "-"],
        input=source, text=True, capture_output=True, timeout=30, check=True)
    return result.stdout.strip()


token = container_python('''
import asyncio, secrets
from datetime import timedelta
from sqlalchemy import select
from app.main import Session, User, LoginSession, now, token_hash
async def run():
    token = secrets.token_urlsafe(48)
    async with Session() as session:
        admin = await session.scalar(select(User).where(User.is_admin == True))
        assert admin
        session.add(LoginSession(user_id=admin.id, token_hash=token_hash(token), expires_at=now() + timedelta(minutes=10)))
        await session.commit()
    print(token)
asyncio.run(run())
''')

try:
    script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, label in [(1440, "desktop"), (390, "mobile")]:
        context = browser.new_context(viewport={{"width": width, "height": 900}})
        context.add_cookies([{{"name": "wpsass_session", "value": {json.dumps(token)}, "domain": "wpsass.it-sefako.com", "path": "/", "httpOnly": True, "secure": True}}])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("https://wpsass.it-sefako.com", wait_until="domcontentloaded")
        page.locator("#adminView:not([hidden])").wait_for()
        page.locator("#adminTable .danger-action").first.click()
        page.locator("#clientDeleteDialog").wait_for(state="visible")
        assert "Supprimer ce client" in page.locator("#clientDeleteDialog").inner_text()
        page.locator("#closeClientDelete").click()
        page.locator("#codexQuota .codex-quota-window").first.wait_for()
        assert "% restants" in page.locator("#codexQuota").inner_text()
        model_select = page.locator("#codexQuota select[name=model]")
        assert model_select.is_visible()
        assert model_select.locator("option").count() > 1
        assert model_select.locator("option[value='']").inner_text() == "Modèle par défaut du Codex CLI"
        page.locator("#adminTable button", has_text="Essai / abonnement").first.click()
        page.locator("#adminDetail select[name=plan_id]").wait_for()
        assert page.locator("#adminDetail select[name=plan_id] option[value='']").inner_text() == "Accès manuel sans offre payante"
        assert page.locator("#adminDetail input[name=site_limit]").is_visible()
        page.locator("[data-admin-tab=billing]").click()
        page.locator("input[name=trial_days]").wait_for()
        assert int(page.locator("input[name=trial_days]").input_value()) >= 1
        assert page.locator("input[name=global_site_limit]").input_value()
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        page.screenshot(path=f"/shots/admin-billing-{{label}}.png")
        print("admin_billing_layout", label, "ok")
        page.locator("[data-admin-tab=smtp]").click()
        page.locator("input[name=host]").wait_for()
        assert int(page.locator("input[name=port]").input_value()) > 0
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert not errors, errors
        print("admin_smtp_layout", label, "ok")
        page.evaluate("profile()")
        page.locator("#profileView:not([hidden])").wait_for()
        assert page.locator("#profileEmail").input_value()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        print("admin_profile_quota", label, "ok")
        context.close()
    browser.close()
'''
    command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "-v", "/tmp/wpsass-shots:/shots", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
    result = subprocess.run(command, input=script, text=True, capture_output=True, timeout=180)
    print(result.stdout.strip())
    if result.returncode:
        raise SystemExit(result.stderr[-1200:])
finally:
    container_python(f'''
import asyncio
from sqlalchemy import delete
from app.main import Session, LoginSession, token_hash
async def run():
    async with Session() as session:
        await session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash({json.dumps(token)})))
        await session.commit()
asyncio.run(run())
''')
