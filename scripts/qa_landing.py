"""Visual and interaction checks for the public Wpsass landing page."""
import subprocess


browser_script = r'''
from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
    for width, height, label in [(1440, 900, "desktop"), (1024, 768, "small-desktop"), (768, 1024, "tablet"), (390, 844, "mobile"), (320, 740, "small-mobile")]:
        context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
        page = context.new_page()
        page_errors = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.goto("https://wpsass.it-sefako.com/", wait_until="networkidle")
        page.locator("#landing:not([hidden])").wait_for()
        assert page.title().startswith("Wpsass")
        assert page.locator(".landing-hero h1").is_visible()
        assert page.locator(".demo-page").evaluate("node => getComputedStyle(node).backgroundImage.includes('studio-demo.webp')")
        image = page.request.get("https://wpsass.it-sefako.com/static/studio-demo.webp")
        assert image.status == 200 and image.headers["content-type"].startswith("image/webp")
        assert page.evaluate("document.documentElement.scrollWidth") <= width + 1, (label, page.evaluate("document.documentElement.scrollWidth"))
        assert page.locator("#publicNav .linkbutton").is_visible()
        page.screenshot(path=f"/shots/landing-{label}-hero.png")
        page.locator(".landing-hero .landing-primary").click()
        assert page.locator("#authView").is_visible() and page.locator("#authTitle").inner_text() == "Créer un compte"
        page.goto("https://wpsass.it-sefako.com/", wait_until="domcontentloaded")
        page.locator("#landing:not([hidden])").wait_for()
        for item in page.locator("#landing [data-reveal]").all():
            item.scroll_into_view_if_needed()
            page.wait_for_timeout(90)
        page.wait_for_timeout(750)
        assert page.locator("#landing [data-reveal]:not(.is-visible)").count() == 0
        assert page.locator(".faq-list details").count() == 4
        page.locator(".faq-list summary").first.click()
        assert page.locator(".faq-list details").first.get_attribute("open") is not None
        page.evaluate("document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, 0)")
        page.wait_for_timeout(120)
        page.screenshot(path=f"/shots/landing-{label}-full.png", full_page=True)
        page.locator("#publicNav .linkbutton").click()
        assert page.locator("#authView").is_visible()
        assert page.locator("#authTitle").inner_text() == "Heureux de vous revoir."
        assert not page_errors, page_errors
        print("landing", label, "layout", True, "faq", True, "login", True)
        context.close()
    reduced = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page = reduced.new_page()
    page.goto("https://wpsass.it-sefako.com/", wait_until="domcontentloaded")
    page.locator("#landing:not([hidden])").wait_for()
    assert page.locator(".landing-hero-copy").is_visible()
    print("reduced_motion", True)
    browser.close()
'''

command = ["docker", "run", "--rm", "-i", "--network", "proxy_net", "-v", "/tmp/wpsass-shots:/shots", "wpsass-agent:local", "sh", "-lc", "python3 -m pip install --user -q playwright && python3 -"]
result = subprocess.run(command, input=browser_script, text=True, capture_output=True, timeout=180)
print(result.stdout.strip())
if result.returncode:
    raise SystemExit(result.stderr[-1800:])
