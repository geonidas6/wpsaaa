"""Small, bounded inventory of a public HTTPS site before a WordPress redesign."""
from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit


def public_url(url: str) -> str:
    if any(ord(char) < 32 for char in url) or len(url) > 2048:
        raise ValueError("Invalid reference URL")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Reference must use public HTTPS")
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("Reference resolved to a non-public address")
    return url


def download_public(url: str, max_bytes: int = 1_000_000) -> tuple[bytes, str, str]:
    """Fetch HTTPS through a validated, pinned public IP, including redirects."""
    temporary_root = Path("/var/lib/wpsass/tmp")
    temporary_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for _ in range(4):
        public_url(url)
        parsed = urlsplit(url)
        hostname = parsed.hostname
        assert hostname is not None
        addresses = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
            raise ValueError("Reference resolved to a non-public address")
        address = addresses[0][4][0]
        pinned = f"{hostname}:443:{'[' + address + ']' if ':' in address else address}"
        with tempfile.TemporaryDirectory(prefix="wpsass-reference-", dir=temporary_root) as temporary:
            body_path = Path(temporary) / "body"
            header_path = Path(temporary) / "headers"
            result = subprocess.run([
                "curl", "--silent", "--show-error", "--http1.1", "--noproxy", "*",
                "--proto", "=https", "--max-time", "15", "--connect-timeout", "6",
                "--max-filesize", str(max_bytes), "--resolve", pinned,
                "--user-agent", "Wpsass-site-inventory/1", "--dump-header", str(header_path),
                "--output", str(body_path), "--write-out", "%{http_code}", url,
            ], capture_output=True, text=True, timeout=20, check=False)
            if result.returncode:
                raise ValueError("Reference request failed")
            status = int(result.stdout.strip()[-3:])
            headers = header_path.read_text(errors="replace").splitlines()
            values = {}
            for line in headers:
                if ":" in line:
                    key, value = line.split(":", 1)
                    values[key.lower()] = value.strip()
            if status in {301, 302, 303, 307, 308}:
                location = values.get("location")
                if not location:
                    raise ValueError("Reference redirect missing location")
                url = urljoin(url, location)
                continue
            if status >= 400 or status < 200:
                raise ValueError(f"Reference HTTP {status}")
            data = body_path.read_bytes()
            if len(data) > max_bytes:
                raise ValueError("Reference response too large")
            return data, url, values.get("content-type", "").split(";", 1)[0].lower()
    raise ValueError("Too many reference redirects")


class InventoryParser(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.links: list[str] = []
        self.logos: list[str] = []
        self.images: list[dict] = []
        self.content: list[str] = []
        self.active: str | None = None
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag in {"script", "style", "noscript"}:
            self.skip += 1
        if self.skip:
            return
        if tag in {"title", "h1", "h2", "h3", "p", "li"} and self.active is None:
            self.active, self.parts = tag, []
        if tag == "a" and data.get("href"):
            self.links.append(urljoin(self.base, data["href"]))
        source = data.get("data-src") or data.get("src")
        if tag == "img" and source:
            variants = [item.strip().split()[0] for item in (data.get("data-srcset") or data.get("srcset") or "").split(",") if item.strip()]
            image_url = urljoin(self.base, variants[-1] if variants else source)
            if image_url.startswith("https://") and len(self.images) < 30:
                self.images.append({"url": image_url, "alt": data.get("alt", "")[:180]})
            marker = (data.get("class", "") + " " + data.get("alt", "") + " " + data.get("id", "")).lower()
            if "logo" in marker:
                if variants:
                    self.logos.append(urljoin(self.base, variants[-1]))
                self.logos.append(urljoin(self.base, source))

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.skip = max(0, self.skip - 1)
        if tag == self.active:
            value = " ".join(" ".join(self.parts).split())
            if value and len(self.content) < 90:
                self.content.append(value[:600])
            self.active, self.parts = None, []

    def handle_data(self, data):
        if self.active and not self.skip:
            self.parts.append(data)


def inventory(url: str, max_pages: int = 24) -> dict:
    origin = urlsplit(public_url(url)).hostname
    queue = [urldefrag(url)[0]]
    seen: set[str] = set()
    pages: list[dict] = []
    logos: list[str] = []
    media: list[dict] = []
    while queue and len(pages) < max_pages:
        target = queue.pop(0)
        if target in seen:
            continue
        seen.add(target)
        try:
            public_url(target)
            html, final_url, mime = download_public(target)
            if mime != "text/html":
                continue
            if not pages:
                origin = urlsplit(final_url).hostname
            if urlsplit(final_url).hostname != origin:
                continue
            parser = InventoryParser(final_url)
            parser.feed(html.decode("utf-8", "replace"))
            pages.append({"url": final_url, "content": parser.content[:55]})
            logos.extend(parser.logos)
            media.extend({**item, "page": final_url} for item in parser.images)
            for link in parser.links:
                link = urldefrag(link)[0]
                parsed = urlsplit(link)
                if parsed.scheme == "https" and parsed.hostname == origin and link not in seen and link not in queue:
                    if not any(parsed.path.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".pdf", ".webp", ".svg")):
                        queue.append(link)
        except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired) as error:
            pages.append({"url": target, "error": str(error)[:160]})
    unique_media = list({item["url"]: item for item in media}.values())[:40]
    return {"source": url, "pages": pages, "logo_candidates": list(dict.fromkeys(logos))[:5],
            "media_candidates": unique_media, "truncated": bool(queue)}


if __name__ == "__main__":
    print(json.dumps(inventory(sys.argv[1]), ensure_ascii=False))
