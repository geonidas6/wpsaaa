"""Small, bounded inventory of a public HTTPS site before a WordPress redesign."""
from __future__ import annotations

import ipaddress
import json
import socket
import sys
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit


def public_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Reference must use public HTTPS")
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("Reference resolved to a non-public address")
    return url


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


class InventoryParser(HTMLParser):
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.links: list[str] = []
        self.logos: list[str] = []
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
        if tag == "img" and data.get("src"):
            marker = (data.get("class", "") + " " + data.get("alt", "") + " " + data.get("id", "")).lower()
            if "logo" in marker:
                variants = [item.strip().split()[0] for item in data.get("srcset", "").split(",") if item.strip()]
                if variants:
                    self.logos.append(urljoin(self.base, variants[-1]))
                self.logos.append(urljoin(self.base, data["src"]))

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


def inventory(url: str, max_pages: int = 12) -> dict:
    origin = urlsplit(public_url(url)).hostname
    opener = urllib.request.build_opener(SafeRedirect())
    queue = [urldefrag(url)[0]]
    seen: set[str] = set()
    pages: list[dict] = []
    logos: list[str] = []
    while queue and len(pages) < max_pages:
        target = queue.pop(0)
        if target in seen:
            continue
        seen.add(target)
        try:
            public_url(target)
            request = urllib.request.Request(target, headers={"User-Agent": "Wpsass-site-inventory/1"})
            with opener.open(request, timeout=12) as response:
                if "text/html" not in response.headers.get("Content-Type", ""):
                    continue
                html = response.read(1_000_001)
                if len(html) > 1_000_000:
                    raise ValueError("Reference page too large")
                final_url = response.geturl()
                if not pages:
                    origin = urlsplit(final_url).hostname
                if urlsplit(final_url).hostname != origin:
                    continue
                charset = response.headers.get_content_charset() or "utf-8"
            parser = InventoryParser(final_url)
            parser.feed(html.decode(charset, "replace"))
            pages.append({"url": final_url, "content": parser.content[:55]})
            logos.extend(parser.logos)
            for link in parser.links:
                link = urldefrag(link)[0]
                parsed = urlsplit(link)
                if parsed.scheme == "https" and parsed.hostname == origin and link not in seen and link not in queue:
                    if not any(parsed.path.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".pdf", ".webp", ".svg")):
                        queue.append(link)
        except (OSError, ValueError, UnicodeError) as error:
            pages.append({"url": target, "error": str(error)[:160]})
    return {"source": url, "pages": pages, "logo_candidates": list(dict.fromkeys(logos))[:5], "truncated": bool(queue)}


if __name__ == "__main__":
    print(json.dumps(inventory(sys.argv[1]), ensure_ascii=False))
