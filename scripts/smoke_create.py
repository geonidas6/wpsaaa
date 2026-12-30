"""Create an isolated Wpsass smoke account/site through the public API."""
import http.cookiejar
import json
import secrets
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
jar = http.cookiejar.CookieJar()
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def post(path, value):
    request = urllib.request.Request(base + path, data=json.dumps(value).encode(), headers={"Content-Type": "application/json", "Origin": base})
    with client.open(request, timeout=30) as response:
        return json.load(response)


password = secrets.token_urlsafe(24)
email = f"wpsass-smoke-{secrets.token_hex(5)}@example.com"
user = post("/api/auth/signup", {"email": email, "password": password})
site = post("/api/sites", {"name": "Atelier Test Wpsass", "description": "Un site vitrine original pour un atelier floral français, avec accueil, présentation et contact.", "language": "fr_FR", "reference_url": None})
path = Path("/etc/wpsass/smoke-account.json")
path.write_text(json.dumps({"email": email, "password": password, "user_id": user["id"], "site_id": site["id"], "url": site["url"]}))
path.chmod(0o600)
print(json.dumps({"user_id": user["id"], "site_id": site["id"], "url": site["url"]}))
