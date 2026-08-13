---
name: recon-header-audit
description: Sub-skill for /recon. Audits HTTP security headers on all in-scope domains — CSP, CORS, HSTS, clickjacking, info disclosure. Writes findings to programs/{slug}/recon/header-audit.md. Use via /recon — not standalone.
---

# Header Audit

Checks security headers on each in-scope domain. Catches CORS misconfigurations, weak/missing CSP, info-disclosure headers, and clickjacking gaps. One HEAD request per URL — very low traffic footprint.

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{base-domain}` — primary www domain
- `{in-scope-domains}` — full list of in-scope web domains
- `{rate-limit}` — max req/sec per program rules
- Output path: `programs/{slug}/recon/header-audit.md`

---

## Step 1: Build the URL list

For each domain in `{in-scope-domains}`, build one HTTPS URL with root path `/`. Also add any high-value API paths found in endpoint-discovery — CORS headers often differ per endpoint.

```
https://{base-domain}/
https://{api-domain}/          # if a distinct API subdomain is in scope
https://{other-domain}/        # repeat for each in-scope domain
```

---

## Step 2: Run the audit

```bash
# Pass all in-scope root URLs as arguments
python3 .claude/skills/recon/header-audit/audit_headers.py \
  https://{base-domain}/ \
  https://{api-domain}/ \
  https://{other-domain}/ \
  --proxy http://127.0.0.1:8080
```

The script sends one `curl -I` (HEAD) per URL and prints findings sorted by severity.

**Rate**: one request per URL, sequential. Well within `{rate-limit}` req/sec.

---

## Step 3: Follow-up CORS check on API endpoints

If any domain returns an `Access-Control-Allow-Origin` header, run an origin reflection test against that domain:

```bash
# Test if the server reflects arbitrary origins
curl -s -k -I --proxy http://127.0.0.1:8080 \
  -H "Origin: https://evil.com" \
  -H "User-Agent: Mozilla/5.0" \
  https://{domain-with-cors-header}/ \
  | grep -i "access-control"

# Test null origin
curl -s -k -I --proxy http://127.0.0.1:8080 \
  -H "Origin: null" \
  -H "User-Agent: Mozilla/5.0" \
  https://{domain-with-cors-header}/ \
  | grep -i "access-control"
```

**Flag as HIGH** if the response reflects `Access-Control-Allow-Origin: https://evil.com` back verbatim. This is a CORS origin reflection vulnerability — exploitable if `Access-Control-Allow-Credentials: true` is also set.

---

## Step 4: Triage findings

| Finding | Action |
|---------|--------|
| Missing HSTS | Check program out-of-scope list — TLS headers are often managed by a WAF/CDN |
| Weak TLS ciphers | Check if WAF/CDN manages TLS — if so, likely OOS |
| Missing CSP | Report if paired with an XSS vector |
| CORS wildcard on API | High priority — report |
| CORS origin reflection + credentials | **Critical — report immediately** |
| `Server:` / `X-Powered-By:` disclosure | Note for tech stack mapping — check program OOS list before reporting |
| Missing X-Frame-Options | Only report if CSP also lacks `frame-ancestors` |

---

## Step 5: Write output

Write `programs/{slug}/recon/header-audit.md`:

```markdown
# {Program Name} — Header Audit

> Recon date: {YYYY-MM-DD}
> URLs audited: {N}
> Findings: {N critical}, {N high}, {N medium}, {N low}, {N info}

---

## Critical / High

| URL | Header | Finding | Value |
|-----|--------|---------|-------|
| `https://api.example.com/` | CORS | Origin reflection + credentials=true | `ACAO: https://evil.com` |

---

## Medium

| URL | Header | Finding |
|-----|--------|---------|
| `https://www.example.fr/` | CSP | Contains unsafe-inline — XSS not fully blocked |

---

## Info / Tech Stack

| URL | Header | Value |
|-----|--------|-------|
| `https://www.example.fr/` | Server | `cloudflare` |
| `https://api.example.com/` | X-Powered-By | `.NET 8` |

---

## Follow-up

- [ ] CORS reflection on `api.example.com` — test with session cookie to confirm exploitability
- [ ] CSP `unsafe-inline` on main site — find an XSS vector to pair with this
```

---

## Gotchas

- **WAF/CDN in front**: some headers (HSTS, TLS) may be set by the WAF/CDN, not the app. Check the program's tech stack and OOS list — weak TLS is often explicitly OOS when a CDN manages it. Focus on app-level headers like CSP and CORS.
- **CORS per-endpoint**: the root `/` may have no CORS headers while `/bff/api/` does — always test API paths separately.
- **HEAD vs GET**: some servers respond differently to HEAD. If `curl -I` returns no interesting headers, retry with `curl -X GET -o /dev/null`.
- **Rate limit**: this step is HEAD requests only — 1 request per URL. No rate concern.
