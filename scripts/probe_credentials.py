"""Check that only a site's owner can reveal its WordPress credentials."""
import http.cookiejar
import json
import secrets
import urllib.error
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())


def client():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def post(opener, path, body):
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Origin": base})
    return opener.open(request, timeout=15)


owner = client()
post(owner, "/api/auth/login", {"email": account["email"], "password": account["password"]}).close()
with owner.open(base + "/api/sites", timeout=15) as result:
    owned_sites = json.load(result)
for site in owned_sites:
    site_secret = dict(line.split("=", 1) for line in (Path("/var/lib/wpsass/sites") / site["id"] / "tenant.env").read_text().splitlines())
    with post(owner, f"/api/sites/{site['id']}/admin-credentials", {}) as response:
        credentials = json.load(response)
        assert response.headers["Cache-Control"] == "no-store"
    assert credentials["username"] == "siteowner"
    assert credentials["password"] == site_secret["ADMIN_PASSWORD"]
other = client()
post(other, "/api/auth/signup", {"email": f"wpsass-credential-probe-{secrets.token_hex(5)}@example.com", "password": secrets.token_urlsafe(24)}).close()
try:
    post(other, f"/api/sites/{account['site_id']}/admin-credentials", {}).close()
    forbidden = False
except urllib.error.HTTPError as error:
    forbidden = error.code == 404
assert forbidden
print("owner_reveal", True, "matches_wordpress_secret", True, "other_account_denied", True)
