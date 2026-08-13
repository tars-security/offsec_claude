# CLAUDE.md

This workspace is an offensive security toolkit for bug bounty research. It provides persistent tooling, skills, and conventions for testing web and mobile targets through responsible disclosure programs.

## Workspace Structure

```
programs/          ← one file per bug bounty program (scope, rules, accounts, tech stack)
.claude/skills/    ← skills available as slash commands
```

## Active Program

The active program slug is set via `ACTIVE_PROGRAM` in `.env` (see `.env.example`). At the start of a session, read `programs/$ACTIVE_PROGRAM/program.md` for scope, rules, and accounts before doing any work.

To switch programs, update `ACTIVE_PROGRAM` in `.env`.

## Skills

| Skill | When to use | Description |
|-------|-------------|-------------|
| `/caido-mode` | Search traffic, replay a request, check HTTP history | Interact with Caido proxy — search history, replay/edit requests, manage scope and findings. |
| `/recon` | Start of a testing session | Run the full recon pipeline for the active program: endpoint discovery, JS secrets, historical surface map, header audit, content discovery. Writes to `programs/{slug}/recon/`. |

## General Rules (All Programs)

- Scope is validated automatically at the start of `/recon` — never test a domain not listed in the active program file
- Route all traffic **to the target** through Caido proxy at `127.0.0.1:8080` — third-party service calls (e.g. archive.org) go direct
- Use test accounts only — never real customer accounts
