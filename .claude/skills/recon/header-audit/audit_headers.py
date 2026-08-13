#!/usr/bin/env python3
"""
Audit HTTP security headers for a list of URLs.
Usage: python3 audit_headers.py <url> [<url2> ...] [--proxy http://127.0.0.1:8080]
Output: structured findings per URL
"""

import re
import sys
import subprocess
import argparse
from urllib.parse import urlparse

# Headers we care about and what we check
CHECKS = [
    # (header_name, check_fn, severity, finding_if_missing, finding_if_present_check)
    # severity: critical / high / medium / low / info
    {
        "header": "content-security-policy",
        "severity_missing": "medium",
        "missing_msg": "No CSP — XSS has no second line of defense",
        "present_check": lambda v: (
            "high" if "unsafe-inline" in v and "unsafe-eval" in v
            else "medium" if "unsafe-inline" in v or "unsafe-eval" in v
            else None
        ),
        "present_msg": lambda v: (
            "CSP contains unsafe-inline + unsafe-eval — effectively bypassed"
            if "unsafe-inline" in v and "unsafe-eval" in v
            else "CSP contains unsafe-inline or unsafe-eval — partially bypassed"
        ),
    },
    {
        "header": "x-frame-options",
        "severity_missing": "low",
        "missing_msg": "No X-Frame-Options — clickjacking possible (check if CSP frame-ancestors covers this)",
        "present_check": None,
    },
    {
        "header": "strict-transport-security",
        "severity_missing": "low",
        "missing_msg": "No HSTS — SSL stripping possible on first visit",
        "present_check": lambda v: (
            "low" if "max-age" in v and int(re.search(r'max-age=(\d+)', v).group(1)) < 31536000
            else None
        ),
        "present_msg": lambda v: "HSTS max-age is less than 1 year",
    },
    {
        "header": "x-content-type-options",
        "severity_missing": "low",
        "missing_msg": "No X-Content-Type-Options — MIME sniffing enabled",
        "present_check": None,
    },
    {
        "header": "permissions-policy",
        "severity_missing": "info",
        "missing_msg": "No Permissions-Policy — browser features unrestricted",
        "present_check": None,
    },
    {
        "header": "referrer-policy",
        "severity_missing": "info",
        "missing_msg": "No Referrer-Policy — full URL may leak in Referer header",
        "present_check": None,
    },
    {
        "header": "access-control-allow-origin",
        "severity_missing": None,  # missing CORS header is fine — only flag when present
        "missing_msg": None,
        "present_check": lambda v: (
            "high" if v.strip() == "*"
            else "medium" if "null" in v
            else None
        ),
        "present_msg": lambda v: (
            "CORS wildcard (*) — any origin can read responses"
            if v.strip() == "*"
            else "CORS allows null origin — exploitable via sandboxed iframe"
        ),
    },
    {
        "header": "access-control-allow-credentials",
        "severity_missing": None,
        "missing_msg": None,
        "present_check": lambda v: (
            "critical" if v.strip().lower() == "true"
            else None
        ),
        "present_msg": lambda v: "CORS allows credentials — check if paired with permissive Allow-Origin",
    },
    {
        "header": "server",
        "severity_missing": None,
        "missing_msg": None,
        "present_check": lambda v: "info" if v else None,
        "present_msg": lambda v: f"Server header discloses: {v}",
    },
    {
        "header": "x-powered-by",
        "severity_missing": None,
        "missing_msg": None,
        "present_check": lambda v: "info" if v else None,
        "present_msg": lambda v: f"X-Powered-By discloses: {v}",
    },
    {
        "header": "x-aspnet-version",
        "severity_missing": None,
        "missing_msg": None,
        "present_check": lambda v: "info" if v else None,
        "present_msg": lambda v: f"X-AspNet-Version discloses: {v}",
    },
]

CORS_CREDENTIALS_WILDCARD_NOTE = (
    "CRITICAL: access-control-allow-credentials: true combined with "
    "access-control-allow-origin: * is an invalid combination per spec — "
    "but check if the server reflects the Origin header dynamically instead."
)


def fetch_headers(url: str, proxy: str | None) -> dict[str, str]:
    cmd = [
        "curl", "-s", "-k", "-I",
        "--max-time", "10",
        "-H", "User-Agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
    ]
    if proxy:
        cmd += ["--proxy", proxy]
    cmd.append(url)

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    headers = {}
    for line in result.stdout.splitlines():
        if ":" in line and not line.startswith("HTTP/"):
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
    return headers


def audit_url(url: str, proxy: str | None) -> list[dict]:
    headers = fetch_headers(url, proxy)
    findings = []

    for check in CHECKS:
        hname = check["header"]
        value = headers.get(hname, "")

        if not value:
            if check["severity_missing"]:
                findings.append({
                    "url": url,
                    "header": hname,
                    "severity": check["severity_missing"],
                    "finding": check["missing_msg"],
                    "value": None,
                })
        else:
            if check.get("present_check"):
                sev = check["present_check"](value.lower())
                if sev:
                    findings.append({
                        "url": url,
                        "header": hname,
                        "severity": sev,
                        "finding": check["present_msg"](value.lower()),
                        "value": value,
                    })

    # Special cross-header check: credentials + wildcard origin
    acao = headers.get("access-control-allow-origin", "")
    acac = headers.get("access-control-allow-credentials", "")
    if acac.lower() == "true" and acao.strip() == "*":
        findings.append({
            "url": url,
            "header": "CORS combo",
            "severity": "critical",
            "finding": CORS_CREDENTIALS_WILDCARD_NOTE,
            "value": f"ACAO: {acao} / ACAC: {acac}",
        })

    return findings


SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--proxy", default=None)
    args = parser.parse_args()

    all_findings = []
    for url in args.urls:
        print(f"[*] Auditing {url}", file=sys.stderr)
        findings = audit_url(url, args.proxy)
        all_findings.extend(findings)

    all_findings.sort(key=lambda f: SEV_ORDER.get(f["severity"], 99))

    current_url = None
    for f in all_findings:
        if f["url"] != current_url:
            current_url = f["url"]
            print(f"\n## {current_url}")
        val_str = f" — value: `{f['value']}`" if f["value"] else ""
        print(f"  [{f['severity'].upper()}] {f['header']}: {f['finding']}{val_str}")

    if not all_findings:
        print("CLEAN — no header issues found")


if __name__ == "__main__":
    main()
