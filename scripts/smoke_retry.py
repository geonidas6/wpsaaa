"""Retry the known second smoke site through the public owner API."""
import http.cookiejar
import json
import urllib.request
from pathlib import Path

base = "https://wpsass.it-sefako.com"
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def post(path, value):
    req = urllib.request.Request(base + path, data=json.dumps(value).encode(), headers={"Content-Type": "application/json", "Origin": base})
    with client.open(req, timeout=20) as result:
        return json.load(result)


post("/api/auth/login", {"email": account["email"], "password": account["password"]})
site = post("/api/sites/7ceab10c-2bc1-4af5-b77a-7a2a143026d7/retry", {})
print(site["slug"], site["status"])
