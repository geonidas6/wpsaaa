"""Exercise admin isolation and reversible impersonation against the live API."""
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


base = "https://wpsass.it-sefako.com"
email = "patriceakotse61@gmail.com"
password = sys.stdin.readline().rstrip("\r\n")
account = json.loads(Path("/etc/wpsass/smoke-account.json").read_text())
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json", "Origin": base}
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method or ("POST" if data is not None else "GET"))
    with client.open(req, timeout=15) as result:
        return json.load(result)


call("/api/auth/login", {"email": email, "password": password})
me = call("/api/me")
assert me["is_admin"] and not me["impersonating"]
overview = call("/api/admin/overview")
assert overview["users"] >= 2 and overview["sites"] >= 2
assert any(user["id"] == account["user_id"] for user in call("/api/admin/users"))
call(f"/api/admin/users/{account['user_id']}/impersonate", {})
me = call("/api/me")
assert me["id"] == account["user_id"] and me["impersonating"] and me["is_admin"]
assert any(site["id"] == account["site_id"] for site in call("/api/sites"))
call("/api/admin/impersonation/stop", {})
me = call("/api/me")
assert me["email"] == email and not me["impersonating"]
actions = [item["action"] for item in call("/api/admin/audit")]
assert "impersonate_start" in actions and "impersonate_stop" in actions
try:
    call(f"/api/admin/users/{account['user_id']}", {"disabled": True}, method="PATCH")
    visitor = urllib.request.Request(base + "/api/auth/login", data=json.dumps({"email": account["email"], "password": account["password"]}).encode(), headers={"Content-Type": "application/json", "Origin": base})
    try:
        urllib.request.urlopen(visitor, timeout=15)
        denied = False
    except urllib.error.HTTPError as error:
        denied = error.code == 401
    assert denied
finally:
    call(f"/api/admin/users/{account['user_id']}", {"disabled": False}, method="PATCH")
print("admin_login", True, "overview", True, "impersonation", True, "audit", True, "suspend_restore", True)
if "--lifecycle" in sys.argv:
    site_id = account["site_id"]
    call(f"/api/admin/sites/{site_id}/stop", {})
    for _ in range(25):
        state = call(f"/api/admin/sites/{site_id}")["site"]["status"]
        if state == "stopped":
            break
        time.sleep(2)
    assert state == "stopped", state
    call(f"/api/admin/sites/{site_id}/start", {})
    for _ in range(35):
        state = call(f"/api/admin/sites/{site_id}")["site"]["status"]
        if state == "waiting_for_input":
            break
        time.sleep(2)
    assert state == "waiting_for_input", state
    print("site_stop_start", True)
if "--retry-start" in sys.argv:
    site_id = account["site_id"]
    call(f"/api/admin/sites/{site_id}/retry", {})
    for _ in range(35):
        state = call(f"/api/admin/sites/{site_id}")["site"]["status"]
        if state == "waiting_for_input":
            break
        time.sleep(2)
    assert state == "waiting_for_input", state
    print("site_start_retry", True)
