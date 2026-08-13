---
name: recon-endpoint-discovery
description: Sub-skill for /recon. Mines Caido HTTP traffic for confirmed live API calls AND fetches in-scope JS files to extract inferred endpoints and query parameters. Writes enriched output to programs/{slug}/recon/endpoints.md. Use via /recon — not standalone.
---

# Endpoint Discovery

Mines Caido HTTP history for JS bundles and API calls. Source of truth: **whatever the user has browsed through Caido is already in history** — start there, fetch missing JS when needed.

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{brand}` — brand keyword for HTTPQL host filters
- `{base-domain}` — primary www domain
- `{in-scope-domains}` — full list of in-scope web domains
- `{rate-limit}` — max req/sec per program rules
- Output path: `programs/{slug}/recon/endpoints.md`

---

## Step 1: Build the HTTPQL host filter

Use `{brand}` (provided by the orchestrator) as the HTTPQL host filter keyword.

Build a HTTPQL fragment:
```
(req.host.cont:"brand1" OR req.host.cont:"brand2")
```

If there's only one brand, drop the parentheses:
```
req.host.cont:"{brand}"
```

---

## Step 2: Collect confirmed live API calls from history

These are the most valuable — real observed requests with known responses.

```bash
cd .claude/skills/caido-mode

# All non-static requests to in-scope hosts (excluding common assets)
npx tsx caido-client.ts search \
  'req.host.cont:"{brand}" AND req.ext.ne:".js" AND req.ext.ne:".css" AND req.ext.ne:".png" AND req.ext.ne:".jpg" AND req.ext.ne:".woff2"' \
  --limit 500
```

Parse the JSON output and collect unique `{method} {path}` pairs. Note the response code. Flag anything with:
- Path containing `/api/`, `/bff/`, `/service`, `/admin`, `/checkout`, `/payment`
- Method is `POST`, `PUT`, `DELETE`, `PATCH`
- Response code 200–299 (confirmed working)

---

## Step 3: Collect JS file URLs from history

```bash
npx tsx caido-client.ts search \
  'req.ext.eq:".js" AND req.host.cont:"{brand}"' \
  --limit 500
```

From the JSON output, extract unique `{scheme}://{host}{path}` URLs. Deduplicate by path (keep one request ID per unique URL). You'll use these request IDs to get full URLs.

**Skip these — they contain no API endpoints:**
- Paths matching `/node_modules/`, `polyfill`, `react`, `next/dist`, `webpack-runtime`
- Filenames like `react.production.min.js`, `framework-*.js`, `commons-*.js`

**Prioritize these:**
- `_app.js`, `main.js`, `app.js` (top-level app bundles)
- Paths under `pages/`, `chunks/pages/`
- Any file whose URL contains your target domain's product names (not vendor names)

---

## Step 4: Fetch and analyze each JS file

For each JS file URL (max 20 files, prioritized by Step 3):

### 4a: Build the full URL from the Caido request

```bash
# Get the request details to find the full URL
npx tsx caido-client.ts get <request-id> --headers-only
```

Extract `host` and `path` from the JSON output to build `https://{host}{path}`.

### 4b: Fetch via Caido proxy to a temp file

```bash
JS_URL="{full-js-url-from-step-3}"  # e.g. https://{base-domain}/_next/static/chunks/pages/index.js
curl -s -k --proxy http://127.0.0.1:8080 \
  -H "Accept-Encoding: identity" \
  "$JS_URL" -o /tmp/recon_js_tmp.js
wc -c /tmp/recon_js_tmp.js   # sanity check — skip if 0 bytes
```

If `curl` returns a 404 or empty file, skip this JS file.

### 4c: Run the extraction script

```bash
python3 .claude/skills/recon/endpoint-discovery/extract_js_endpoints.py \
  /tmp/recon_js_tmp.js
```

Output lines are prefixed `PATH:` or `PARAM:`. Collect them.

```bash
rm /tmp/recon_js_tmp.js
```

---

## Step 5: Aggregate and deduplicate

Merge all `PATH:` lines across all JS files + confirmed API calls from Step 2.

Group by path prefix:
- `/bff/api/` → BFF layer
- `/api/` → generic API
- `/service*` → legacy .NET services
- `/customer`, `/checkout`, `/myaccount` → SPA pages / routes

For each endpoint, note:
- **Method(s)** — from observed Caido history (Step 2) or inferred from JS patterns (GET if read-like path, POST if action-like)
- **Params** — query params from `PARAM:` lines associated with that path, or from the URL itself
- **Source** — `observed` (seen in Caido history) vs `inferred` (found in JS only)
- **IDOR flag** — path contains `{param}`, a numeric ID segment, or `customerId`/`orderId`/`userId`

---

## Step 6: Write output

Write (or overwrite) `programs/{slug}/recon/endpoints.md` using this structure:

```markdown
# {Program Name} — Endpoint Map

> Recon date: {YYYY-MM-DD}  
> Method: Caido history + JS bundle analysis  
> JS files analyzed: {list filenames}  
> Confirmed live endpoints: {N}  
> Inferred from JS: {N}

---

## Architecture Overview

{One paragraph: BFF? Legacy .NET? Next.js? Note distinct apps and base paths.}

---

## {Service Group 1 Name} — {observed|inferred}

| Method | Endpoint | Params | Notes |
|--------|----------|--------|-------|
| `GET` | `/bff/api/user/{customerId}` | — | **IDOR candidate** — customer ID in URL |
| `PUT` | `/bff/api/user/{customerId}` | body: `{firstname, lastname, email, birthdate}` | Update profile |

---

## {Service Group 2 Name}

...

---

## Priority Targets

| # | Endpoint | Why |
|---|----------|-----|
| 1 | `PUT /bff/api/user/{customerId}` | ID in path, PII response |
| 2 | ... | ... |
```

**Group ordering**: payment/financial first, then account/profile, then orders, then everything else.

**IDOR flagging rules**: mark as IDOR candidate if path contains a variable segment AND the response plausibly contains another user's data.

---

## Gotchas

- **Caido `get-response` floods context**: for JS files > 50KB, always fetch via curl to `/tmp/` and grep — never pipe `get-response` output directly into context analysis.
- **Minified paths may be split across concatenations**: `"/bff/api" + "/user/" + id` won't be caught by simple string matching. Check for partial matches like `"/bff/api"` too.
- **Next.js chunks**: the `_buildManifest.js` file lists every page route — always fetch this one if present.
- **The API proxy path**: some endpoints call `/bff/api/…` which internally calls `api.{target}.com` — Caido history may show both. Deduplicate by the frontend-facing path only.
- **Rate limit**: respect `{rate-limit}` req/sec from program rules. Add `--max-time 2` to curl calls and a short sleep between large JS fetches if running many files.
