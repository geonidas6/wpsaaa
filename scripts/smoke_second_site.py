"""Exercise a completed editorial site without missing business details."""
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
site = post("/api/sites", {
    "name": "Carnet des jardins imaginaires",
    "description": "Créer un magazine de démonstration consacré aux jardins imaginaires. Le contenu est explicitement fictif et éditorial : aucun commerce, aucune collecte de contact, aucun formulaire, aucune coordonnée réelle nécessaire. Pages Accueil, À propos et trois articles originaux. Site complet en français, design distinctif, navigation et responsive vérifiés.",
    "language": "fr_FR", "reference_url": None,
})
print(json.dumps({"site_id": site["id"], "url": site["url"]}))
