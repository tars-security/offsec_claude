---
name: recon-js-secrets
description: Sub-skill for /recon. Scans in-scope JS bundles for leaked secrets, API keys, tokens, and internal URLs. Reads JS file list from endpoint-discovery output. Writes findings to programs/{slug}/recon/js-secrets.md. Use via /recon — not standalone.
---

# JS Secrets Scanner

Scans JS bundles already fetched during endpoint-discovery for secrets, API keys, tokens, and internal URLs that shouldn't be in client-side code.

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{base-domain}` — primary www domain
- `{rate-limit}` — max req/sec per program rules
- JS file URLs — read from `programs/{slug}/recon/endpoints.md`, the "JS files analyzed" header line
- Output path: `programs/{slug}/recon/js-secrets.md`

---

## Step 1: Get the JS file list

Read `programs/{slug}/recon/endpoints.md` and extract the filenames listed under `JS files analyzed:`. Reconstruct their full URLs using `{base-domain}`.

If `endpoints.md` doesn't exist yet, tell the user: "Run endpoint-discovery first."

---

## Step 2: Fetch and scan each JS file

For each JS URL (same list as endpoint-discovery used, max 20 files):

```bash
JS_URL="{js-url-from-endpoints-md}"  # e.g. https://{base-domain}/_next/static/chunks/pages/index.js

curl -s -k --proxy http://127.0.0.1:8080 \
  -H "Accept-Encoding: identity" \
  "$JS_URL" -o /tmp/recon_secrets_tmp.js

# Only scan if file is non-empty
if [ -s /tmp/recon_secrets_tmp.js ]; then
  python3 .claude/skills/recon/js-secrets/scan_js_secrets.py \
    /tmp/recon_secrets_tmp.js \
    --url "$JS_URL"
fi

rm -f /tmp/recon_secrets_tmp.js
```

Collect all `SECRET:` and `URL:` output lines. Note which JS file each came from.

**Rate limit**: add a 0.5s sleep between files if scanning more than 5 files.

---

## Step 3: Triage findings

For each finding, assess severity before writing output:

| Type | Auto-severity | Notes |
|------|---------------|-------|
| `aws_access_key`, `stripe_key`, `github_token` | **Critical** | Real credentials — stop and alert immediately |
| `jwt_token` | **High** | Check if it's a hardcoded signing secret vs. a sample token |
| `api_key_assignment`, `bearer_token` | **Medium** | Verify the key is real (non-placeholder) by checking context lines |
| `internal_url`, `internal_hostname` | **Low–Medium** | Check program OOS list — internal IPs are often intentional. Note but verify before reporting. |
| `password_assignment` | **Medium** | Almost always test credentials — check if matching real infra |
| `dotnet_internal` | **Low** | Admin/debug paths — note for content-discovery follow-up |

For `jwt_token` matches: check 2 lines of context around the match. If surrounded by `verify(`, `decode(`, or `sign(` it may be a signing secret rather than a sample — flag as Critical.

---

## Step 4: Write output

Write `programs/{slug}/recon/js-secrets.md`:

```markdown
# {Program Name} — JS Secrets Scan

> Recon date: {YYYY-MM-DD}
> JS files scanned: {N}
> Findings: {N} secrets, {N} internal URLs

---

## Critical / High

| Type | Value (truncated) | JS File | Line |
|------|--------------------|---------|------|
| `jwt_token` | `eyJhbGci...` | `_app.js` | 1247 |

---

## Medium

| Type | Value (truncated) | JS File | Line |
|------|--------------------|---------|------|
| `api_key_assignment` | `x-api-key: "abc123..."` | `pages/checkout.js` | 89 |

---

## Notes / False Positives

- `internal_url` findings skipped — check `programs/{slug}/program.md` OOS list before reporting
- `password_assignment` at `pages/login.js:12` — value is `"password"` placeholder, skipped

---

## Follow-up

- [ ] Verify `jwt_token` at `_app.js:1247` — is this a signing secret?
- [ ] Feed `dotnet_internal` paths into content-discovery
```

If no findings: write "CLEAN — no secrets or internal URLs found in {N} JS files scanned."

---

## Gotchas

- **Minified JS**: patterns still work since we match on string content, not formatting.
- **Internal IPs in JS**: check the program's OOS list — some programs explicitly mark internal IPs as intentional. Note them but verify exploitability before reporting.
- **JWT sample tokens**: Next.js and auth libraries ship with example JWTs in their bundle. Always check context before escalating.
- **Rate limit**: 5 req/sec max. Fetching 20 JS files = add sleeps.
