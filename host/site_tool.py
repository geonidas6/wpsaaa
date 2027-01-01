#!/usr/bin/env python3
"""Site-scoped WordPress command bridge for the Codex runner."""
import json
import os
import socket
import sys


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 site_tool.py wp <wp-cli arguments...> | elementor ... | media <uploaded-file-name> [title] | asset <original-image-in-/work/assets> [title] | reference-media <inventory-id> [title] | deploy-theme <slug> | deploy-plugin <slug> | preview", file=sys.stderr)
        return 2
    request = {
        "site_id": os.environ["WPSASS_SITE_ID"],
        "token": os.environ["WPSASS_SITE_TOKEN"],
        "action": sys.argv[1],
        "args": sys.argv[2:],
    }
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(180)
        sock.connect("/run/wpsass/tools.sock")
        sock.sendall(json.dumps(request).encode() + b"\n")
        data = bytearray()
        while not data.endswith(b"\n"):
            chunk = sock.recv(65536)
            if not chunk:
                break
            data.extend(chunk)
    result = json.loads(data)
    print(result.get("output", ""))
    return int(result.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
