"""Exercise live chat progress and the closed-drawer badge in a disposable studio."""
import json
import subprocess


def container_python(source):
    result = subprocess.run(["docker", "compose", "--env-file", "/etc/wpsass/platform.env", "-p", "wpsass", "exec", "-T", "web", "python", "-"],
                            input=source, text=True, capture_output=True, timeout=30, check=True)
    return result.stdout.strip()


fixture = json.loads(container_python('''
import asyncio, json, secrets
from datetime import timedelta
from app.main import Session, User, Site, Job, Message, LoginSession, now, token_hash
async def run():
    token = secrets.token_urlsafe(40)
    unique = secrets.token_hex(8)
    async with Session() as session:
        user = User(email=f"progress-ui-{unique}@example.invalid", password_hash="test")
        session.add(user); await session.flush()
        site = Site(user_id=user.id, name="Progression", slug=f"progress-ui-{unique}", description="Test", status="updating")
        session.add(site); await session.flush()
        job = Job(site_id=site.id, kind="build", status="running", started_at=now(), lease_until=now()+timedelta(minutes=5))
        session.add(job)
        session.add(Message(site_id=site.id, role="user", content="Améliore mon site."))
        session.add(LoginSession(user_id=user.id, token_hash=token_hash(token), expires_at=now()+timedelta(minutes=5)))
        await session.commit()
        print(json.dumps({"token":token,"site_id":site.id,"user_id":user.id,"job_id":job.id}))
asyncio.run(run())
'''))

try:
    script = f'''
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    pages = []
    for width in [1440,390]:
        context = browser.new_context(viewport={{"width":width,"height":900}})
        context.add_cookies([{{"name":"wpsass_session","value":{json.dumps(fixture['token'])},"domain":"wpsass.it-sefako.com","path":"/","httpOnly":True,"secure":True}}])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("https://wpsass.it-sefako.com", wait_until="domcontentloaded")
        page.evaluate("id => openStudio(id)", {json.dumps(fixture['site_id'])})
        page.locator("#studioView:not([hidden])").wait_for()
        page.locator("#chatMessages .chat-message.user").wait_for(state="attached")
        pages.append((width, context, page, errors))
    print("READY",flush=True)
    for width, context, page, errors in pages:
        page.locator("#assistantToggleText", has_text="1 étape à lire").wait_for(timeout=15000)
        page.locator("#assistantToggle").click()
        page.locator("#chatMessages .chat-message.progress", has_text="Je vérifie la page Contact.").wait_for()
        assert page.locator("#chatMessages .progress-label").text_content().strip() == "Étape du travail"
        assert "étape à lire" not in page.locator("#assistantToggleText").inner_text()
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (width, page.evaluate("document.documentElement.scrollWidth"))
        print("chat_progress_ui",width,"ok",flush=True)
        context.close()
    browser.close()
'''
    process = subprocess.Popen(["docker", "run", "--rm", "-i", "--network", "proxy_net", "wpsass-agent:local",
                                "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    process.stdin.write(script)
    process.stdin.close()
    first = process.stdout.readline().strip()
    assert first == "READY", (first, process.stderr.read()[-2000:])
    result = container_python(f'''
import asyncio
import httpx
from app import main as platform
async def run():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=platform.app),base_url=platform.PUBLIC_URL) as http:
        response=await http.post("/internal/jobs/{fixture['job_id']}/progress",headers={{"X-Provisioner-Token":platform.PROVISIONER_TOKEN}},json={{"text":"Je vérifie la page Contact."}})
        assert response.status_code==200 and response.json()["stored"],response.text
asyncio.run(run())
''')
    assert not result
    output = process.stdout.read()
    errors = process.stderr.read()
    assert process.wait(timeout=30) == 0, errors[-2000:]
    print(output.strip())
finally:
    container_python(f'''
import asyncio
from sqlalchemy import delete
from app.main import Session,Event,Message,Job,Site,LoginSession,User
async def run():
    async with Session() as session:
        await session.execute(delete(Event).where(Event.site_id=={json.dumps(fixture['site_id'])}))
        await session.execute(delete(Message).where(Message.site_id=={json.dumps(fixture['site_id'])}))
        await session.execute(delete(Job).where(Job.site_id=={json.dumps(fixture['site_id'])}))
        await session.execute(delete(Site).where(Site.id=={json.dumps(fixture['site_id'])}))
        await session.execute(delete(LoginSession).where(LoginSession.user_id=={json.dumps(fixture['user_id'])}))
        await session.execute(delete(User).where(User.id=={json.dumps(fixture['user_id'])}))
        await session.commit()
asyncio.run(run())
''')
