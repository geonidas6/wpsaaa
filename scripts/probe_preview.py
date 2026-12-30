"""Verify private live preview and one-use tickets without printing them."""
import http.cookiejar
import json
import urllib.error
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
owner = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def post(path, value):
    request = urllib.request.Request(base + path, data=json.dumps(value).encode(), headers={"Content-Type": "application/json", "Origin": base})
    with owner.open(request, timeout=15) as result:
        return json.load(result)


post("/api/auth/login", {"email": account["email"], "password": account["password"]})
ticket = post(f"/api/sites/{account['site_id']}/preview-ticket", {})["url"]
try:
    urllib.request.urlopen(account["url"], timeout=15)
    public_status = 200
except urllib.error.HTTPError as error:
    public_status = error.code
with owner.open(ticket, timeout=15) as result:
    preview_status = result.status
with owner.open(account["url"] + "/wp-content/plugins/elementor/assets/css/frontend.min.css", timeout=15) as result:
    private_asset_status = result.status
try:
    urllib.request.urlopen(account["url"] + "/wp-content/plugins/elementor/assets/css/frontend.min.css", timeout=15)
    public_asset_status = 200
except urllib.error.HTTPError as error:
    public_asset_status = error.code
try:
    urllib.request.urlopen(ticket, timeout=15)
    replay_status = 200
except urllib.error.HTTPError as error:
    replay_status = error.code
print("public_status", public_status, "preview_status", preview_status, "replay_status", replay_status, "private_asset_status", private_asset_status, "public_asset_status", public_asset_status)
assert (public_status, preview_status, replay_status, private_asset_status, public_asset_status) == (403, 200, 403, 200, 403)
