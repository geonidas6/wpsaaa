"""Check the live owner and admin quality panels without changing a customer site."""
import json
import subprocess


def container_python(source):
    result = subprocess.run(["docker", "compose", "--env-file", "/etc/wpsass/platform.env", "-p", "wpsass", "exec", "-T", "web", "python", "-"],
                            input=source, text=True, capture_output=True, timeout=30, check=True)
    return result.stdout.strip()


fixture = json.loads(container_python('''
import asyncio,json,secrets
from datetime import timedelta
from sqlalchemy import select
from app.main import Session,Site,User,QualityReview,LoginSession,token_hash,now
async def run():
    async with Session() as session:
        review=await session.scalar(select(QualityReview).limit(1))
        assert review,"No site quality report available"
        site=await session.get(Site,review.site_id)
        admin=await session.scalar(select(User).where(User.is_admin==True).limit(1))
        assert site and admin
        owner_token,admin_token=secrets.token_urlsafe(40),secrets.token_urlsafe(40)
        session.add_all([LoginSession(user_id=site.user_id,token_hash=token_hash(owner_token),expires_at=now()+timedelta(minutes=10)),LoginSession(user_id=admin.id,token_hash=token_hash(admin_token),expires_at=now()+timedelta(minutes=10))])
        await session.commit()
        print(json.dumps({"site_id":site.id,"owner_token":owner_token,"admin_token":admin_token}))
asyncio.run(run())
'''))
try:
    script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as playwright:
    browser=playwright.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox","--disable-dev-shm-usage"])
    for width in (390,320):
      for role,token in [("owner",{json.dumps(fixture["owner_token"])}),("admin",{json.dumps(fixture["admin_token"])})]:
        context=browser.new_context(viewport={{"width":width,"height":844}})
        context.add_cookies([{{"name":"wpsass_session","value":token,"domain":"wpsass.it-sefako.com","path":"/","httpOnly":True,"secure":True}}])
        page=context.new_page(); errors=[]; page.on("pageerror",lambda error: errors.append(str(error)))
        page.goto("https://wpsass.it-sefako.com",wait_until="domcontentloaded")
        if role=="owner":
            page.locator('.site-card[data-site-id="{fixture["site_id"]}"] .site-manage-link').click()
            page.locator("#qualityPanel",has_text="vue(s) contrôlée(s)").wait_for()
            assert "Qualité du site" in page.locator("#qualityPanel").inner_text()
            assert "vue(s) contrôlée(s)" in page.locator("#qualityPanel").inner_text()
        else:
            page.evaluate("admin()")
            page.locator("#adminView:not([hidden])").wait_for()
            page.evaluate("adminSiteDetail('{fixture["site_id"]}')")
            page.locator("#adminDetail h3",has_text="Qualité du site").wait_for()
            assert "vue(s) contrôlée(s)" in page.locator("#adminDetail").inner_text()
        assert not errors,errors
        assert page.evaluate("document.documentElement.scrollWidth")<=width+1
        print("quality_panel",role,width,"mobile_ok")
        context.close()
    browser.close()
'''
    result = subprocess.run(["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local", "python3", "-"],
                            input=script, text=True, capture_output=True, timeout=180, check=False)
    print(result.stdout.strip())
    if result.returncode:
        raise RuntimeError(result.stderr[-1200:])
finally:
    container_python(f'''
import asyncio
from sqlalchemy import delete
from app.main import Session,LoginSession,token_hash
async def run():
    async with Session() as session:
        await session.execute(delete(LoginSession).where(LoginSession.token_hash.in_([token_hash({json.dumps(fixture["owner_token"])}),token_hash({json.dumps(fixture["admin_token"])})])))
        await session.commit()
asyncio.run(run())
''')
