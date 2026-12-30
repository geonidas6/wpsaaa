"""Probe the real Codex-container -> site tool socket path without printing secrets."""
import os
import subprocess
from pathlib import Path

site_id = "a83014b6-2af5-4302-bff3-7fd00d4b4f93"
tenant = Path("/var/lib/wpsass/sites") / site_id
token = dict(line.split("=", 1) for line in (tenant / "tenant.env").read_text().splitlines())["SITE_TOKEN"]
env = {**os.environ, "WPSASS_SITE_TOKEN": token}
command = [
    "docker", "run", "--rm", "--network", "wpsass-site-a83014b6-2af_private",
    "--user", "10001:10001", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "1g", "-v", f"/var/lib/wpsass/agents/{site_id}:/work",
    "-v", "/run/wpsass/tools.sock:/run/wpsass/tools.sock",
    "-e", f"WPSASS_SITE_ID={site_id}", "-e", "WPSASS_SITE_TOKEN",
    "wpsass-agent:local", "python3", "/work/site_tool.py", "wp", "core", "version",
]
result = subprocess.run(command, env=env, text=True, capture_output=True)
print("exit", result.returncode)
print((result.stdout + result.stderr)[-1000:])
