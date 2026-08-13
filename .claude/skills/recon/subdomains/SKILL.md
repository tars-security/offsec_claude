---
name: recon-subdomains
description: Sub-skill for /recon. Enumerates subdomains via certificate transparency logs (crt.sh, with a certspotter fallback since crt.sh is frequently overloaded) for root domains covered by a wildcard scope entry. Writes to programs/{slug}/recon/subdomains.md. Use via /recon — not standalone.
---

# Subdomain Enumeration — Certificate Transparency

Queries certificate transparency logs for subdomains of any root domain covered by a wildcard scope entry (e.g. `*.example.com`). Purely passive — no requests hit the target during discovery.

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{in-scope-domains}` — full list of in-scope web domains from `program.md`
- Output path: `programs/{slug}/recon/subdomains.md`

---

## Step 1: Build the root domain list

Scan `{in-scope-domains}` for wildcard entries (pattern `*.example.com`). For each one, strip the `*.` — that's a root domain to query.

```
*.example.com  →  example.com
```

If `{in-scope-domains}` has **no wildcard entries**, still query the apex of `{base-domain}` (e.g. `example.com` from `www.example.com`) — but anything found there is **not** auto-in-scope; it only feeds the "Needs Verification" bucket (Step 4).

---

## Step 2: Query crt.sh, falling back to certspotter

**crt.sh is flaky** — during testing it 502'd and timed out on nearly every call. `-f --retry-all-errors` is required for curl's retry to actually trigger on a 502 (without `-f`, curl treats an HTTP error body as a "successful" transfer and never retries).

Repeat for each root domain from Step 1:

```bash
DOMAIN="{root-domain}"

curl -s -f --retry 3 --retry-delay 3 --retry-all-errors --max-time 25 \
  "https://crt.sh/?q=%25.${DOMAIN}&output=json" \
  -o "/tmp/crtsh_{slug}_${DOMAIN}.json"

if [ ! -s "/tmp/crtsh_{slug}_${DOMAIN}.json" ]; then
  echo "[!] crt.sh failed for $DOMAIN — falling back to certspotter"
  curl -s --retry 2 --retry-delay 3 --max-time 25 \
    "https://api.certspotter.com/v1/issuances?domain=${DOMAIN}&include_subdomains=true&expand=dns_names" \
    -o "/tmp/certspotter_{slug}_${DOMAIN}.json"
fi
```

This is a third-party API call (crt.sh / certspotter), not the target — route it **direct**, not through the Caido proxy, per the workspace's general rule.

---

## Step 3: Parse and filter

Certificates are frequently shared across unrelated domains (SAN pollution) — a cert covering `{root-domain}` can also list a completely different company's domain as a SAN. **Always filter to hostnames ending in the queried root domain**; do not trust the raw API output as-is.

```bash
python3 -c "
import json, re, glob

domain = '${DOMAIN}'
names = set()

for f in glob.glob(f'/tmp/crtsh_{slug}_{domain}.json'):
    try:
        for entry in json.load(open(f)):
            for line in entry.get('name_value', '').splitlines():
                names.add(line.strip().lower())
    except Exception:
        pass

for f in glob.glob(f'/tmp/certspotter_{slug}_{domain}.json'):
    try:
        for entry in json.load(open(f)):
            for n in entry.get('dns_names', []):
                names.add(n.strip().lower())
    except Exception:
        pass

hostname_re = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\$')
suffix = '.' + domain
filtered = set()
for n in names:
    n = n.lstrip('*.')
    if n == domain or n.endswith(suffix):
        if hostname_re.match(n):
            filtered.add(n)

for n in sorted(filtered):
    print(n)
print(f'# {len(filtered)} unique subdomains for {domain} (from {len(names)} raw names)')
"
```

Run once per root domain from Step 1, collect the output lists.

---

## Step 4: Classify against scope

For each discovered hostname:

| Bucket | Criteria |
|--------|----------|
| **Already known** | Exact match to an entry already in `{in-scope-domains}` |
| **New — in scope** | Matches a wildcard entry from Step 1 (e.g. anything under `*.example.com`) and is NOT already known |
| **Needs verification** | Same registrable domain but the program's scope only lists specific hosts, no wildcard covering it (e.g. discovered `foo.example.fr` when only `www.example.fr` is listed, no `*.example.fr` wildcard) |
| **Out of scope** | Different root domain entirely, even if branded similarly (e.g. `example.net` when only `*.example.com` is in scope) — note it, do not test it |

**Do not treat "shares the brand name" as in-scope.** Only an exact listed host or a match against an actual wildcard entry counts.

---

## Step 5: Write output

Write `programs/{slug}/recon/subdomains.md`:

```markdown
# {Program Name} — Subdomain Enumeration

> Recon date: {YYYY-MM-DD}
> Source: crt.sh / certspotter (certificate transparency, passive)
> Root domains queried: {list}
> Total unique hostnames found: {N}

---

## New — In Scope (wildcard match)

| Hostname | Matches | Notes |
|----------|---------|-------|
| `admin.example.com` | `*.example.com` | Unclear purpose — worth a HEAD request |
| `internal-tool.example.com` | `*.example.com` | Internal-sounding name — check what it responds with |

---

## Already Known

{N} hostnames already in `{in-scope-domains}` — skipped, see program.md.

---

## Needs Verification (same brand, unclear scope)

| Hostname | Why unclear |
|----------|-------------|
| ... | No wildcard entry covers this apex |

Do not test these until scope is confirmed — ask the user or re-check `program.md`.

---

## Out of Scope

| Hostname | Reason |
|----------|--------|
| `example.net` | Different root domain, not covered by `*.example.com` |

---

## Follow-up

- [ ] Live-check "New — In Scope" hosts (Step 6, optional, requires VPN)
- [ ] Feed confirmed-live new hosts into header-audit and content-discovery on the next `/recon` run
```

---

## Step 6 (optional): Live verification

Only run this against hostnames classified **New — In Scope** in Step 4. This step touches the target — requires VPN connected per the active program's mandatory rules, and must respect its rate limit.

```bash
curl -s -o /dev/null -w "%{http_code}\n" --max-time 10 \
  -x http://127.0.0.1:8080 -k \
  "https://{new-subdomain}/"
```

Sleep between requests to stay under the program's rate limit. Note which hosts respond (any code, including 403/401 — that still means "alive") vs which time out or NXDOMAIN.

---

## Gotchas

- **crt.sh is unreliable in practice** — 502s and timeouts were the norm, not the exception, during testing. Always let the certspotter fallback run; don't treat an empty crt.sh result as "no subdomains exist."
- **curl won't retry a 502 without `-f`** — plain `--retry-all-errors` silently does nothing on an HTTP error response unless `-f`/`--fail` is also set, because curl otherwise considers "got a response body" a success.
- **SAN pollution is real, not theoretical** — querying a root domain can return completely unrelated domains in the raw certspotter/crt.sh output, because those domains share a certificate (and thus a SAN list) with the queried domain. The suffix filter in Step 3 is not optional.
- **Branding ≠ scope.** A subdomain matching the company name does not mean it's in scope — only an actual wildcard entry or explicit listing does. `*.example.com` does not cover `example.net`, `example.fr`, or any other TLD variant unless that TLD also has its own wildcard entry.
- **No active requests during discovery (Steps 1–5)** — this is purely a query against crt.sh/certspotter, third-party services, not the target. Only Step 6 touches the target and needs VPN + rate-limit compliance.
