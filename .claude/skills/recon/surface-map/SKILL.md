---
name: recon-surface-map
description: Sub-skill for /recon. Mines Wayback Machine CDX API for historical URLs on in-scope domains — finds endpoints that were never browsed in the current session. Writes to programs/{slug}/recon/surface-map.md. Use via /recon — not standalone.
---

# Surface Map — Historical URL Mining

Queries the Wayback Machine CDX API for archived URLs on each in-scope domain. Surfaces paths that exist in archive history but may not appear in Caido traffic — old API versions, deprecated endpoints, admin paths, legacy services.

No active scanning — CDX is a read-only archive query.

---

## Inputs (provided by /recon)

- `{slug}` — program directory name
- `{brand}` — brand keyword
- `{base-domain}` — primary www domain
- `{in-scope-domains}` — full list of in-scope web domains
- Output path: `programs/{slug}/recon/surface-map.md`

---

## Step 1: Build the domain list

Use `{in-scope-domains}` from the orchestrator. Query one representative domain per TLD group — CDX results are domain-specific, but shared codebases mean `{base-domain}` covers most paths. Query distinct subdomains (e.g. `api.*`) separately as they have independent histories.

Priority order:
1. `{base-domain}` — main domain, most CDX history
2. Any `api.*` or distinct subdomain — separate app surface
3. Any additional in-scope hostnames

Skip mobile app entries (e.g. `com.*`, `id*`).

---

## Step 2: Run CDX query per domain

Run one query per in-scope domain from `{in-scope-domains}`. Sleep 3s between domains to avoid CDX rate limiting.

```bash
# Repeat for each domain in {in-scope-domains}
python3 .claude/skills/recon/surface-map/fetch_cdx.py \
  {domain} \
  --limit 5000 \
  > /tmp/cdx_{slug}_{domain_slug}.txt

sleep 3
```

Use `--limit 5000` for the primary domain, `--limit 2000` for secondary domains.

The script prints stderr stats (`# Total: N unique interesting URLs`) — log these counts.

---

## Step 3: Cross-reference with known endpoints

Load `programs/{slug}/recon/endpoints.md` (from endpoint-discovery). Any path that appears in the CDX output but NOT in endpoints.md is a **new discovery**.

```bash
# Extract known paths from endpoints.md (grep method+path table lines)
grep -oP '`[A-Z]+`\s*\|\s*`(/[^`]+)`' programs/{slug}/recon/endpoints.md \
  | grep -oP '(/[^`]+)' > /tmp/known_paths.txt

# Find CDX paths not in known list
comm -23 \
  <(cat /tmp/cdx_*.txt | grep -oP '(?<=\.fr|\.com)(/[^\s?]+)' | sort -u) \
  <(sort /tmp/known_paths.txt) \
  > /tmp/new_paths.txt
```

---

## Step 4: Triage new paths

For each new path, classify:

| Priority | Criteria |
|----------|----------|
| **High** | Contains `/api/`, `/bff/`, `/admin/`, `/payment`, `/voucher`, `/loyalty`, `/order/{id}` |
| **Medium** | Contains `/account`, `/customer`, `/checkout`, `/gift`, `/promo` |
| **Low** | Static-ish pages, marketing paths, old blog/press paths |

Flag paths with numeric segments or `{id}`-like patterns as **IDOR candidates**.

Note paths that returned 200 historically but now return 404 — may indicate removed endpoints worth probing (`.NET 8 migration` could have introduced regressions).

---

## Step 5: Write output

Write `programs/{slug}/recon/surface-map.md`:

```markdown
# {Program Name} — Historical Surface Map

> Recon date: {YYYY-MM-DD}
> Source: Wayback Machine CDX API
> Domains queried: {in-scope-domains}
> Total archived URLs: {N}
> New (not in endpoint-discovery): {N}

---

## High Priority — New Discoveries

| Domain | Path | Last seen | Notes |
|--------|------|-----------|-------|
| www.example.fr | `/bff/api/voucher/redeem` | 2024-11 | **IDOR candidate** — voucher ID in path |
| api.example.com | `/v2/orders/{orderId}/refund` | 2023-08 | Old API version — may still be active |

---

## Medium Priority

| Domain | Path | Last seen | Notes |
|--------|------|-----------|-------|
| ...    | ...  | ...       | ...   |

---

## Paths to probe in content-discovery

Feed these base paths to the `content-discovery` sub-skill (ffuf):
- `/bff/api/voucher/`
- `/v2/`
- `/admin/`

---

## Already known (in endpoint-discovery)

Skipped — {N} paths already in endpoints.md.
```

---

## Gotchas

- **CDX rate limiting**: web.archive.org occasionally returns 429. If it does, wait 60s and retry. The script uses `--limit` to cap results.
- **Backend migrations**: if the program changelog mentions a recent migration, old paths may have changed structure. Check the changelog in `programs/{slug}/program.md` and skip obsolete path patterns noted there.
- **Distinct subdomains have separate CDX history**: always query `api.*` and other subdomains separately — they are different apps with independent endpoint sets.
- **New in-scope domains**: recently added domains have less CDX history but are worth checking — they may be less hardened.
- **No active requests to target**: CDX is purely an archive query to web.archive.org — no requests hit the target during this step.
