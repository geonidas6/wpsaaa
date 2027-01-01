"""Read the authenticated host Codex account's published rate-limit windows."""
import json
import math
import os
import re
import selectors
import shutil
import subprocess
import time

from provisioner import CODEX_AUTH, CODEX_BIN, ROOT, api


def read_codex_status() -> tuple[list[dict], list[dict]]:
    work = ROOT / "codex-usage"
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    home = ROOT / "codex-usage-home"
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not CODEX_AUTH.is_file():
        raise RuntimeError("Codex authentication unavailable")
    local_auth = home / "auth.json"
    if not local_auth.exists() or CODEX_AUTH.stat().st_mtime > local_auth.stat().st_mtime:
        shutil.copy2(CODEX_AUTH, local_auth)
        os.chmod(local_auth, 0o600)
    with subprocess.Popen([str(CODEX_BIN), "app-server", "--listen", "stdio://"], cwd=work,
                          env={**os.environ, "CODEX_HOME": str(home)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process, selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 10
        buffer = b""

        def send(message):
            process.stdin.write(json.dumps(message).encode() + b"\n")
            process.stdin.flush()

        def response(request_id):
            nonlocal buffer
            while time.monotonic() < deadline:
                if b"\n" not in buffer:
                    if not selector.select(max(0, deadline - time.monotonic())):
                        break
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    buffer += chunk
                    continue
                line, buffer = buffer.split(b"\n", 1)
                message = json.loads(line)
                if message.get("id") == request_id:
                    if "error" in message:
                        raise RuntimeError("Codex usage unavailable")
                    return message["result"]
            raise TimeoutError("Codex usage timeout")

        try:
            send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "wpsass", "version": "1.0.0"}}})
            response(1)
            send({"method": "initialized"})
            send({"id": 2, "method": "model/list", "params": {}})
            try:
                catalog = response(2)
            except (RuntimeError, TimeoutError):
                catalog = {}
            send({"id": 3, "method": "account/rateLimits/read"})
            try:
                data = response(3)
            except (RuntimeError, TimeoutError):
                data = {}
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
    limits = (data.get("rateLimitsByLimitId") or {}).get("codex") or data.get("rateLimits") or {}
    windows = []
    for kind in ("primary", "secondary"):
        value = limits.get(kind)
        if not isinstance(value, dict):
            continue
        used = value.get("usedPercent")
        if not isinstance(used, (int, float)) or not math.isfinite(used):
            continue
        duration = value.get("windowDurationMins")
        resets_at = value.get("resetsAt")
        windows.append({"kind": kind, "duration_minutes": duration if isinstance(duration, int) and 1 <= duration <= 20160 else None,
                        "remaining_percent": max(0, min(100, 100 - used)),
                        "resets_at": resets_at if isinstance(resets_at, int) and resets_at >= 0 else None})
    models = []
    seen = set()
    for item in catalog.get("data", []):
        model_id = item.get("id")
        name = item.get("displayName") or model_id
        if (item.get("hidden") or not isinstance(model_id, str) or
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", model_id) or
                not isinstance(name, str) or not 1 <= len(name) <= 100 or model_id in seen):
            continue
        models.append({"id": model_id, "name": name})
        seen.add(model_id)
        if len(models) == 100:
            break
    return windows, models


def publish_forever() -> None:
    while True:
        try:
            windows, models = read_codex_status()
            if windows:
                api("/internal/codex/usage", {"windows": windows})
            if models:
                api("/internal/codex/models", {"models": models})
        except Exception as error:
            print(f"Codex usage refresh failed: {type(error).__name__}", flush=True)
        time.sleep(60)
