#!/usr/bin/env python3
"""
Scan a JS file for leaked secrets, API keys, tokens, and internal URLs.
Usage: python3 scan_js_secrets.py <file.js> [--url <source-url>]
Output: lines prefixed SECRET: or URL:
"""

import re
import sys
import argparse

PATTERNS = [
    # Generic high-signal patterns first
    ("aws_access_key",      r'AKIA[0-9A-Z]{16}'),
    ("aws_secret_key",      r'(?i)aws.{0,20}secret.{0,20}["\']([A-Za-z0-9/+=]{40})["\']'),
    ("google_api_key",      r'AIza[0-9A-Za-z\-_]{35}'),
    ("google_oauth",        r'ya29\.[0-9A-Za-z\-_]+'),
    ("github_token",        r'gh[pousr]_[A-Za-z0-9]{36,}'),
    ("stripe_key",          r'(?:sk|pk)_(?:live|test)_[0-9a-zA-Z]{24,}'),
    ("sendgrid_key",        r'SG\.[a-zA-Z0-9\-_]{22,}\.[a-zA-Z0-9\-_]{43,}'),
    ("twilio_sid",          r'AC[a-z0-9]{32}'),
    ("mailchimp_key",       r'[0-9a-f]{32}-us[0-9]{1,2}'),
    ("jwt_token",           r'eyJ[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]{10,}'),
    ("bearer_token",        r'(?i)bearer\s+([a-zA-Z0-9\-_.=]{20,})'),
    ("basic_auth_header",   r'(?i)authorization["\s:]+basic\s+([a-zA-Z0-9+/=]{20,})'),
    ("private_key_header",  r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----'),
    # Generic secret assignment patterns
    ("api_key_assignment",  r'(?i)(?:api_?key|apikey|api_?secret|client_?secret|access_?token|auth_?token|secret_?key)["\s]*[:=]["\s]*["\']([a-zA-Z0-9\-_.]{16,})["\']'),
    ("password_assignment", r'(?i)(?:password|passwd|pwd)["\s]*[:=]["\s]*["\']([^"\']{8,})["\']'),
    # Internal/private URLs that shouldn't be in client JS
    ("internal_url",        r'https?://(?:10\.|172\.(?:1[6-9]|2[0-9]|3[01])\.|192\.168\.|localhost|127\.0\.0\.1)[^\s"\'<>]+'),
    ("internal_hostname",   r'https?://[a-z0-9\-]+\.(?:internal|local|corp|intranet|lan|priv)[^\s"\'<>]*'),
    # Target-specific: .NET internal service paths
    ("dotnet_internal",     r'(?i)/(?:umbraco|elmah|trace\.axd|webresource\.axd|scriptresource\.axd)[^\s"\'<>]*'),
]

# Patterns that are almost always false positives — skip matches containing these
NOISE = [
    "example.com", "example.org", "localhost:3000", "localhost:8080",
    "placeholder", "YOUR_KEY", "YOUR_TOKEN", "INSERT_", "REPLACE_",
    "xxxxxxxxxx", "0000000000",
]


def scan(content: str, source_url: str = "") -> list[tuple[str, str, int]]:
    findings = []
    lines = content.splitlines()

    for lineno, line in enumerate(lines, 1):
        for name, pattern in PATTERNS:
            for m in re.finditer(pattern, line):
                value = m.group(0)
                if any(noise.lower() in value.lower() for noise in NOISE):
                    continue
                # Skip minified lines that are clearly just variable names
                if len(value) < 8:
                    continue
                findings.append((name, value.strip(), lineno))

    return findings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file")
    parser.add_argument("--url", default="", help="Source URL of the JS file (for output context)")
    args = parser.parse_args()

    try:
        content = open(args.file).read()
    except FileNotFoundError:
        print(f"[!] File not found: {args.file}", file=sys.stderr)
        sys.exit(1)

    findings = scan(content, args.url)

    if args.url:
        print(f"# Source: {args.url}")

    if not findings:
        print("CLEAN")
        return

    seen = set()
    for name, value, lineno in findings:
        key = (name, value)
        if key in seen:
            continue
        seen.add(key)
        prefix = "URL:" if "url" in name else "SECRET:"
        print(f"{prefix} [{name}] line {lineno}: {value[:120]}")


if __name__ == "__main__":
    main()
