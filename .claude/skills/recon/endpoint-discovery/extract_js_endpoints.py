#!/usr/bin/env python3
"""
Extract API endpoints and query parameters from a minified JavaScript file.
Reads from a file path argument or stdin.

Output: plain-text list of discovered paths and params, one per line,
prefixed with "PATH:" or "PARAM:" for easy parsing by the caller.
"""

import sys
import re

# API path prefixes worth extracting (extend as needed per program)
API_PREFIXES = (
    '/api/', '/bff/', '/service', '/customer', '/checkout',
    '/myaccount', '/basket', '/payment', '/auth', '/oauth',
    '/graphql', '/v1/', '/v2/', '/v3/',
)

# File extensions that are never API endpoints
ASSET_EXTENSIONS = re.compile(
    r'\.(png|jpg|jpeg|gif|svg|ico|woff|woff2|ttf|eot|otf|css|html|map|json|txt|pdf)(\?|$)',
    re.IGNORECASE
)


def is_api_path(path):
    if not path.startswith('/'):
        return False
    if ASSET_EXTENSIONS.search(path):
        return False
    for prefix in API_PREFIXES:
        if path.lower().startswith(prefix):
            return True
    # At least two path segments and no obvious static content
    segments = [s for s in path.split('/') if s]
    return len(segments) >= 2 and not re.search(r'\.(js|ts|jsx|tsx|vue|scss|less)$', path)


def extract_paths(content):
    found = set()

    # Single-quoted, double-quoted, backtick strings that start with /
    for pattern in [
        r'"((?:/[a-zA-Z0-9_${}-]+){2,}(?:\?[^"]*)?)"',
        r"'((?:/[a-zA-Z0-9_${}-]+){2,}(?:\?[^']*)?)'",
        r'`((?:/[a-zA-Z0-9_${}-]+){2,}(?:\?[^`]*)?)`',
    ]:
        for m in re.finditer(pattern, content):
            p = m.group(1)
            # Replace template placeholders with {param}
            p = re.sub(r'\$\{[^}]+\}', '{param}', p)
            if is_api_path(p):
                found.add(p)

    # fetch( and axios.get/post/put/delete calls
    fetch_pat = re.compile(
        r'(?:fetch|axios\.(?:get|post|put|delete|patch))\s*\(\s*["\`\'](https?://[^"\'`\s]+|/[^"\'`\s]{3,})',
        re.IGNORECASE
    )
    for m in fetch_pat.finditer(content):
        url = m.group(1)
        if url.startswith('http'):
            # Extract path from absolute URL
            mp = re.match(r'https?://[^/]+(/.+)', url)
            if mp:
                url = mp.group(1)
        url = re.sub(r'\$\{[^}]+\}', '{param}', url)
        if is_api_path(url):
            found.add(url)

    return sorted(found)


def extract_params(content):
    found = set()

    # ?param= and &param= patterns in URL strings
    for m in re.finditer(r'[?&]([a-zA-Z_][a-zA-Z0-9_]{1,40})=', content):
        found.add(m.group(1))

    # URLSearchParams.append/set("param", ...)
    for m in re.finditer(
        r'(?:searchParams|params|query)\.(?:append|set|get|has)\s*\(\s*["\']([a-zA-Z_][a-zA-Z0-9_]{1,40})["\']',
        content
    ):
        found.add(m.group(1))

    # {paramName: ...} inside fetch body objects — heuristic: camelCase keys near API paths
    for m in re.finditer(r'"([a-z][a-zA-Z0-9]{2,30})":\s*(?:["\d\[{]|true|false|null)', content):
        key = m.group(1)
        # Filter out obvious non-param keys (CSS classes, i18n, etc.)
        if re.search(r'(color|font|size|margin|padding|class|style|label|title|text|src|href|icon)', key, re.I):
            continue
        found.add(key)

    return sorted(found)


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding='utf-8', errors='replace') as f:
            content = f.read()
    else:
        content = sys.stdin.read()

    paths = extract_paths(content)
    params = extract_params(content)

    for p in paths:
        print(f"PATH:{p}")
    for p in params:
        print(f"PARAM:{p}")

    print(f"SUMMARY:paths={len(paths)},params={len(params)}", file=sys.stderr)


if __name__ == '__main__':
    main()
