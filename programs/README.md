# programs/

One subfolder per bug bounty program, named by slug (e.g. `programs/acme/`). Everything under here except this file is gitignored — program folders hold scope, rules, and test-account credentials, so they never get committed.

Each program folder is expected to contain:

- `program.md` — scope, rules, test accounts, tech stack, reward tiers. See `CLAUDE.md` at the repo root for the exact fields Claude expects.
- `recon/` — output written by `/recon`'s sub-skills (subdomains, endpoints, JS secrets, surface map, header audit, content discovery).

To start working on a program, create `programs/<slug>/program.md` and set `ACTIVE_PROGRAM=<slug>` in `.env`.
