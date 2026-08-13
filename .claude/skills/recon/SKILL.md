---
name: recon
description: Recon pipeline for the active bug bounty program. Runs only when /recon is explicitly called. Runs 6 sub-skills in order — subdomain enumeration (certificate transparency), endpoint discovery (Caido history + JS bundles), JS secrets scan, Wayback CDX historical surface map, security header audit, and ffuf content discovery. Writes all output to programs/{slug}/recon/.
---

# /recon — Recon Orchestrator

Runs all recon sub-skills for the **active program** and writes output under `programs/{slug}/recon/`.

## Step 0: Resolve the active program

```bash
grep '^ACTIVE_PROGRAM=' .env
```

Extract the slug from the `ACTIVE_PROGRAM` value. Example: `ACTIVE_PROGRAM=example` → slug = `example`.

Read `programs/{slug}/program.md` and extract:

- **`{slug}`** — program directory name (e.g. `example`)
- **`{brand}`** — brand keyword for HTTPQL filters: the shared SLD across in-scope domains (e.g. `example` from `example.fr`, `api.example.com`)
- **`{base-domain}`** — primary www domain (e.g. `www.example.fr`)
- **`{in-scope-domains}`** — full list of in-scope web domains from the **Targets (In-Scope)** section
- **`{rate-limit}`** — req/sec limit from **Mandatory Rules** (e.g. `5`)

Pass all five to every sub-skill. Sub-skills use these placeholders — never hardcode program-specific values.

Set:
- **Program file**: `programs/{slug}/program.md`  
- **Recon dir**: `programs/{slug}/recon/`

```bash
mkdir -p programs/{slug}/recon
```

## Scope Guard

Before running any sub-skill, print the resolved scope and validate it:

```
[SCOPE] Active program: {slug}
[SCOPE] In-scope domains: {in-scope-domains}
[SCOPE] Rate limit: {rate-limit} req/sec
```

**Hard stop if:**
- `{in-scope-domains}` is empty or couldn't be parsed from `program.md` — stop and ask the user to check the **Targets (In-Scope)** section
- Any domain a sub-skill would touch is NOT in `{in-scope-domains}` — stop and name the offending domain

Never proceed past this point with an unresolved or empty scope.

---

## Step 1: Verify Caido is reachable

```bash
cd .claude/skills/caido-mode && npx tsx caido-client.ts health
```

If this fails, tell the user: "Caido is not reachable at 127.0.0.1:8080. Start Caido and retry."

## Step 2: Run sub-skills in order

Read each sub-skill's `SKILL.md` and execute its instructions in full before moving to the next. Pass `{slug}` and the in-scope domains extracted from the program file.

| # | Sub-skill | Path | Output file |
|---|-----------|------|-------------|
| 1 | Subdomain Enumeration | `.claude/skills/recon/subdomains/SKILL.md` | `programs/{slug}/recon/subdomains.md` |
| 2 | Endpoint Discovery | `.claude/skills/recon/endpoint-discovery/SKILL.md` | `programs/{slug}/recon/endpoints.md` |
| 3 | JS Secrets | `.claude/skills/recon/js-secrets/SKILL.md` | `programs/{slug}/recon/js-secrets.md` |
| 4 | Surface Map | `.claude/skills/recon/surface-map/SKILL.md` | `programs/{slug}/recon/surface-map.md` |
| 5 | Header Audit | `.claude/skills/recon/header-audit/SKILL.md` | `programs/{slug}/recon/header-audit.md` |
| 6 | Content Discovery | `.claude/skills/recon/content-discovery/SKILL.md` | `programs/{slug}/recon/content-discovery.md` |

## Step 3: Report

After all sub-skills complete, produce a consolidated report:

**Summary paragraph** — cover all 6 sub-skills:
- Subdomain Enumeration: N root domains queried, N new in-scope hosts found, N flagged needs-verification, N out-of-scope noted
- Endpoint Discovery: N JS files analyzed, N confirmed live endpoints, N inferred from JS
- JS Secrets: N secrets found (list types) or CLEAN
- Surface Map: N historical URLs retrieved, N new paths not in endpoint-discovery
- Header Audit: N issues found (list severities) — highlight any CORS misconfig
- Content Discovery: N hits (N × 200, N × 403, N × 405)

**Top 5 priority targets** — pick the highest-impact findings across all sub-skills. Order: Critical secrets or CORS first, then IDOR candidates, then payment/voucher endpoints, then admin paths, then new in-scope subdomains worth a first look, then 403s worth retrying.

| # | Finding | Source | Why |
|---|---------|--------|-----|
| 1 | ... | subdomains / endpoint-discovery / js-secrets / ... | ... |

**Gaps to fill** — call out what's missing so the user knows what to do next:
- "Checkout flow not in Caido history — browse it with account 1, then re-run `/recon`"
- "No session cookie found — log in manually through Caido, then re-run content-discovery"
- "api.example.com CORS finding needs manual confirmation with a real session"
- "New in-scope subdomain admin.example.com found — not yet covered by header-audit/content-discovery, add it to the next `/recon` run's domain list"
