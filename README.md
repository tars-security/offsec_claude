# offsec-claude

A Claude Code workspace for bug bounty research: persistent skills, recon pipelines, and conventions for testing web targets through responsible disclosure programs, driven from the terminal and wired into [Caido](https://caido.io) as the intercepting proxy.

## How it works
- `programs/<slug>/program.md` — one file per bug bounty program: scope, rules, test accounts, tech stack. Not tracked in git (gitignored) since it holds credentials and target-specific info.
- `ACTIVE_PROGRAM` in `.env` selects which program file Claude reads at the start of a session.
- `.claude/skills/` — slash commands (`/recon`, `/caido-mode`) that automate recon and proxy interaction. `.claude/skills/caido-mode` is a symlink into `.agents/skills/caido-mode`, where the actual skill content lives — this is how the official [Caido skill installer](https://docs.caido.io/app/tutorials/skills) lays it out (one real copy, symlinked per agent), tracked by `skills-lock.json`. Leave the symlink in place; don't flatten it into a copy.
- **Browse the target through Caido before running `/recon`.** Endpoint discovery and JS secrets both mine *whatever HTTP history already exists* rather than crawling live — run `/recon` against a target with no browsing history yet and those two steps come back mostly empty.

## `/recon` sub-skills

`/recon` runs these six sub-skills in order, writing each output to `programs/<slug>/recon/`:

1. **Subdomain Enumeration** — queries certificate transparency logs (crt.sh, falling back to certspotter) to find subdomains under any wildcard scope entry, purely passively.
2. **Endpoint Discovery** — mines Caido's HTTP history and fetched JS bundles to build a map of confirmed and inferred API endpoints.
3. **JS Secrets** — scans the JS bundles pulled during endpoint discovery for leaked API keys, tokens, and internal URLs.
4. **Surface Map** — queries the Wayback Machine's CDX API for historical URLs on in-scope domains, surfacing old endpoints that were never browsed live.
5. **Header Audit** — sends a HEAD request to each in-scope domain to catch missing/weak security headers and CORS misconfigurations.
6. **Content Discovery** — runs a rate-limited `ffuf` wordlist scan against in-scope base paths to find hidden admin panels, API versions, and debug endpoints.

## Setup

**Requirements:** Docker, an Anthropic API/OAuth token, a running Caido instance with a [Personal Access Token](https://docs.caido.io/dashboard/guides/create_pat.html).

1. Clone the repo and copy the env template:
   ```bash
   cp .env.example .env
   ```
2. Fill in `.env`:
   - `ANTHROPIC_AUTH_TOKEN` — your Claude Code auth token
   - `CAIDO_PAT` — Caido Personal Access Token (Dashboard → Developer → Personal Access Tokens)
   - `ACTIVE_PROGRAM` — slug of the program to work on (must match a folder under `programs/`)
3. Create your program file at `programs/<slug>/program.md`, describing scope, rules, and test accounts (see the fields Claude expects listed in `CLAUDE.md`).
4. Install the `caido-mode` skill's dependencies (its `node_modules` is gitignored, so this is a one-time step per clone — see the [Caido skills docs](https://docs.caido.io/app/tutorials/skills)):
   ```bash
   cd .agents/skills/caido-mode && npm install && cd -
   ```
5. Build and run the container (it mounts the repo and runs with host networking so Claude can reach Caido on `127.0.0.1:8080`):
   ```bash
   docker compose build
   docker compose run --rm bugbounty
   ```
6. Inside the container, start Claude Code and work from the active program's scope:
   ```bash
   claude
   ```
   Use `/recon` to run the full recon pipeline (subdomains, endpoints, JS secrets, historical surface map, headers, content discovery), and `/caido-mode` to search HTTP history, replay requests, and manage findings — all against the program set in `ACTIVE_PROGRAM`.

To switch targets, update `ACTIVE_PROGRAM` in `.env` and add the corresponding `programs/<slug>/program.md`.
