#!/usr/bin/env python3
"""
Fetch historical URLs for a domain from the Wayback Machine CDX API.
Usage: python3 fetch_cdx.py <domain> [--limit 5000] [--proxy http://127.0.0.1:8080]
Output: one URL per line, deduplicated, filtered to interesting paths only
"""

import re
import sys
import time
import argparse
import urllib.request
import urllib.parse
import urllib.error

# Extensions that are never interesting
SKIP_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp", ".avif",
    ".woff", ".woff2", ".ttf", ".eot",
    ".css",
    ".mp4", ".webm", ".mp3",
    ".pdf", ".zip",
}

# Path fragments that signal interesting endpoints
INTERESTING = [
    "/api/", "/bff/", "/service", "/admin", "/checkout", "/payment",
    "/account", "/customer", "/order", "/voucher", "/loyalty", "/reward",
    "/cart", "/basket", "/wishlist", "/gift", "/promo", "/coupon",
    "/auth", "/login", "/token", "/session", "/oauth",
    "/graphql", "/rpc", "/ws",
    ".json", ".xml", ".ashx", ".asmx",
]

# Skip these — noise with no bounty value
SKIP_FRAGMENTS = [
    "/node_modules/", "/_next/static/", "/static/", "/assets/",
    "/__webpack", "/_buildManifest", "polyfill", "webpack-runtime",
    "react.production", "framework-", "commons-",
]


def is_interesting(url: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    ext = "." + path.rsplit(".", 1)[-1] if "." in path.split("/")[-1] else ""
    if ext in SKIP_EXTENSIONS:
        return False
    if any(f in path for f in SKIP_FRAGMENTS):
        return False
    # Keep if it matches an interesting fragment OR has no extension (likely an endpoint)
    has_interesting = any(f in path for f in INTERESTING)
    no_ext = ext == "" or ext not in {".js", ".html", ".htm"}
    return has_interesting or no_ext


def fetch_cdx(domain: str, limit: int, proxy: str | None) -> list[str]:
    params = urllib.parse.urlencode({
        "url": f"{domain}/*",
        "output": "text",
        "fl": "original",
        "collapse": "urlkey",
        "limit": limit,
        "filter": "statuscode:200",
    })
    cdx_url = f"https://web.archive.org/cdx/search/cdx?{params}"

    opener = urllib.request.build_opener()
    if proxy:
        opener.add_handler(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener.addheaders = [("User-Agent", "Mozilla/5.0 (compatible; security-researcher)")]

    try:
        with opener.open(cdx_url, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        print(f"[!] CDX fetch failed: {e}", file=sys.stderr)
        sys.exit(1)

    urls = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or not line.startswith("http"):
            continue
        if is_interesting(line):
            urls.append(line)

    return urls


def deduplicate(urls: list[str]) -> list[str]:
    seen_paths = {}
    for url in urls:
        parsed = urllib.parse.urlparse(url)
        # Normalize: strip query params for dedup key, keep one URL per unique path
        key = parsed.netloc + parsed.path.rstrip("/").lower()
        if key not in seen_paths:
            seen_paths[key] = url
    return sorted(seen_paths.values())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", help="Domain to query (e.g. www.example.fr)")
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--proxy", default=None, help="HTTP proxy (e.g. http://127.0.0.1:8080)")
    args = parser.parse_args()

    urls = fetch_cdx(args.domain, args.limit, args.proxy)
    urls = deduplicate(urls)

    for url in urls:
        print(url)

    print(f"# Total: {len(urls)} unique interesting URLs", file=sys.stderr)


if __name__ == "__main__":
    main()
