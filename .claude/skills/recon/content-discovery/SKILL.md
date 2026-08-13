---
name: recon-content-discovery
description: Sub-skill for /recon. Runs ffuf against in-scope base URLs to discover hidden paths — admin panels, API versions, debug endpoints. Rate-limited to 5 req/sec per program rules. Writes to programs/{slug}/recon/content-discovery.md. Use via /recon — not standalone.
---

# Content Discovery

Runs targeted ffuf wordlist scans against in-scope base paths. Finds admin panels, undocumented API versions, debug endpoints, and leftover configuration files missed by browsing or JS analysis.

**Hard rate limit: `-rate {rate-limit} -t 1` always.**

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{base-domain}` — primary www domain
- `{in-scope-domains}` — full list of in-scope web domains
- `{rate-limit}` — max req/sec per program rules
- Priority base paths — from `programs/{slug}/recon/surface-map.md` (Follow-up section)
- Output path: `programs/{slug}/recon/content-discovery.md`

---

## Step 1: Build the target list

Run ffuf against these targets in order:

| Target | Base URL | Why |
|--------|----------|-----|
| Main site root | `https://{base-domain}/FUZZ` | Admin paths, debug endpoints |
| Additional domains | `https://{other-domain}/FUZZ` | Repeat for each domain in `{in-scope-domains}` |
| Priority paths | From surface-map follow-up (e.g. `/api/FUZZ`) | Depth scan on interesting prefixes |

Only run priority path scans if surface-map found specific prefixes worth probing.

---

## Step 2: Run ffuf

```bash
WORDLIST=".claude/skills/recon/content-discovery/wordlist.txt"
COOKIE=$(python3 -c "import json; print(json.load(open('programs/{slug}/session-1.json'))['cookieHeader'])" 2>/dev/null || echo "")

# Repeat this block for each domain in {in-scope-domains}
ffuf \
  -u "https://{domain}/FUZZ" \
  -w "$WORDLIST" \
  -rate {rate-limit} -t 1 \
  -mc 200,201,301,302,403,405 \
  -fc 404 \
  -H "User-Agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36" \
  $([ -n "$COOKIE" ] && echo "-b \"$COOKIE\"") \
  -x http://127.0.0.1:8080 \
  -o /tmp/ffuf_{domain_slug}.json -of json \
  -s
```

**Flags explained:**
- `-rate {rate-limit} -t 1` — rate from program rules, 1 thread. Non-negotiable.
- `-mc 200,201,301,302,403,405` — include 403 (path exists but blocked) and 405 (wrong method — endpoint exists)
- `-fc 404` — filter out not-found
- `-x http://127.0.0.1:8080` — route through Caido so hits appear in history
- `-s` — silent mode (no progress bar, cleaner output)
- `-of json` — JSON output for parsing

**If no session cookie available**: log in manually through the browser with Caido proxy active — authenticated scans reveal more paths.

---

## Step 3: Priority path depth scan

For each prefix flagged by surface-map (e.g. `/bff/api/`):

```bash
ffuf \
  -u "https://{base-domain}/{priority-prefix}/FUZZ" \
  -w "$WORDLIST" \
  -rate {rate-limit} -t 1 \
  -mc 200,201,301,302,403,405 \
  -fc 404 \
  -H "User-Agent: Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36" \
  -b "$COOKIE" \
  -x http://127.0.0.1:8080 \
  -o /tmp/ffuf_bff.json -of json \
  -s
```

Run one prefix at a time. Sleep 5s between targets.

---

## Step 4: Parse and triage results

Parse the JSON output files:

```bash
python3 -c "
import json, glob, sys

findings = []
for f in glob.glob('/tmp/ffuf_*.json'):
    try:
        data = json.load(open(f))
        for r in data.get('results', []):
            findings.append({
                'url': r['url'],
                'status': r['status'],
                'length': r['length'],
                'words': r['words'],
            })
    except Exception as e:
        print(f'[!] {f}: {e}', file=sys.stderr)

findings.sort(key=lambda x: (x['status'], -x['length']))
for f in findings:
    print(f\"{f['status']} {f['length']:>8} bytes  {f['url']}\")
"
```

Triage by status code:

| Status | Priority | Notes |
|--------|----------|-------|
| 200 | **High** | Path exists and responds — investigate content |
| 403 | **Medium** | Path exists but access denied — try with auth, different method, or path traversal |
| 405 | **Medium** | Endpoint exists, wrong method — try POST/PUT/DELETE |
| 301/302 | **Low** | Redirect — follow and check destination |

Flag as **critical priority** if path contains: `admin`, `backoffice`, `elmah`, `swagger`, `actuator`, `debug`, `config`, `appsettings`.

---

## Step 5: Write output

Write `programs/{slug}/recon/content-discovery.md`:

```markdown
# {Program Name} — Content Discovery

> Recon date: {YYYY-MM-DD}
> Tool: ffuf @ 5 req/sec, 1 thread
> Wordlist: {N} entries
> Targets: {in-scope-domains}
> Hits: {N} total ({N} × 200, {N} × 403, {N} × 405)

---

## High Priority (200 OK)

| URL | Status | Size | Notes |
|-----|--------|------|-------|
| `https://api.example.com/swagger` | 200 | 12,400 | **API docs exposed — review for undocumented endpoints** |

---

## Access Denied (403) — Exists but Blocked

| URL | Status | Notes |
|-----|--------|-------|
| `https://www.example.fr/admin` | 403 | Try with auth cookie |

---

## Method Not Allowed (405)

| URL | Status | Notes |
|-----|--------|-------|
| `https://api.example.com/graphql` | 405 | Try POST with GraphQL introspection body |

---

## Follow-up

- [ ] `https://api.example.com/swagger` — enumerate all endpoints from Swagger UI
- [ ] `https://www.example.fr/admin` — retry with session-1.json cookie
- [ ] `https://api.example.com/graphql` — POST `{"query":"{__schema{types{name}}}"}`
```

---

## Gotchas

- **WAF will 403 aggressive scans**: `-rate {rate-limit} -t 1` is the ceiling per program rules. Going over may trigger blocking or banning.
- **403 ≠ non-existent**: WAFs return 403 for many paths that exist behind them — always retry 403s with a valid session cookie.
- **Depth scan priority paths**: the root wordlist won't recurse — explicitly scan interesting prefixes found in surface-map (e.g. `/api/FUZZ`, `/admin/FUZZ`).
- **Swagger/OpenAPI**: if found, pull the full spec — it lists every endpoint including ones never browsed.
- **`-s` flag**: silent mode suppresses the progress bar. Remove it temporarily if you want to monitor progress.
- **Clean up**: `rm -f /tmp/ffuf_*.json` after writing the output file.
