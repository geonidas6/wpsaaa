"""Check real API ownership boundaries against a second account."""
import http.cookiejar
import json
import secrets
import urllib.error
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
site_id = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())["site_id"]
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json", "Origin": base}
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with client.open(req, timeout=15) as result:
            return result.status
    except urllib.error.HTTPError as error:
        return error.code


email = f"wpsass-isolation-{secrets.token_hex(5)}@example.com"
assert request("/api/auth/signup", "POST", {"email": email, "password": secrets.token_urlsafe(24)}) == 200
checks = [
    (f"/api/sites/{site_id}", "GET", None),
    (f"/api/sites/{site_id}/messages", "GET", None),
    (f"/api/sites/{site_id}/events", "GET", None),
    (f"/api/sites/{site_id}/wp-admin-ticket", "POST", {}),
    (f"/api/sites/{site_id}/preview-ticket", "POST", {}),
    (f"/api/sites/{site_id}/retry", "POST", {}),
    (f"/api/sites/{site_id}/messages", "POST", {"content": "Test interdit"}),
]
for path, method, data in checks:
    code = request(path, method, data)
    print(method, path.rsplit("/", 1)[-1], code)
    assert code == 404
assert request("/api/admin/overview") == 403
print("admin_denied", True)
