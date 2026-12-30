"""Exercise owner access to WordPress without printing the short-lived ticket."""
import http.cookiejar
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def post(path, value):
    req = urllib.request.Request(base + path, data=json.dumps(value).encode(), headers={"Content-Type": "application/json", "Origin": base})
    with client.open(req, timeout=15) as result:
        return json.load(result)


post("/api/auth/login", {"email": account["email"], "password": account["password"]})
site_id = sys.argv[1] if len(sys.argv) > 1 else account["site_id"]
ticket = post(f"/api/sites/{site_id}/wp-admin-ticket", {})["url"]
with client.open(ticket, timeout=20) as result:
    final = result.geturl()
    print("admin_status", result.status, "admin_path", urllib.parse.urlparse(final).path)
try:
    client.open(ticket, timeout=15)
    print("replay_rejected", False)
except urllib.error.HTTPError as error:
    print("replay_rejected", error.code == 403)
