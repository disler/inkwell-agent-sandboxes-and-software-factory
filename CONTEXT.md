# CONTEXT.md

## What this project is

"Factory In A Box" nests three tiers: **Inkwell**, a minimalist blog-writing
app (the payload); the **Super Simple Software Factory**, a deterministic
Python pipeline that runs coding agents as bounded phases (plan, build, test,
review); and a **sandbox mount system**, host-side `just` recipes that stand
the app and factory up on a disposable exe.dev VM in about 10 seconds. The
point is agents shipping code end to end without a human in the loop, while
the two sensitive credentials (exe.dev account, OpenRouter provisioning key)
never leave the host.

## Stack

- **App (Inkwell)**: TypeScript, Bun + `bun:sqlite`, zero dependencies,
  vanilla JS front end. No package manager beyond `bun`.
- **Factory**: Python (PEP-723 single-file scripts run via `uv run`).
- **Orchestration/command surface**: `just` (namespaced recipe modules).
- **Sandbox host scripts**: shell (bash/zsh) under `sandbox_mount/`.

## Layout

- `apps/inkwell/` — the app: `server.ts`, `server.test.ts` (30 tests), `public/`.
- `adws/` — the factory: 12 ADW (AI Developer Workflow) Python scripts and
  `adw_modules/` (agents, gates, tracer, etc.); `adw_data/` holds runtime state.
- `sandbox_mount/` — host (`host/`) and guest (`guest/`) code that crosses the
  VM boundary (run records, provisioning script, model config).
- `just/` — the command surface, split into `inkwell`, `adw`, `sbx`, `local`,
  `obs` namespaces (see root `justfile`).
- `.claude/skills/` — the `sssf` (factory) and `sssf-sandbox-orchestrator`
  (host-only) skills, plus their cookbooks/references.
- `specs/`, `ai_docs/`, `app_docs/`, `prompts/`, `images/` — plans, measured
  facts, generated write-ups, ready-made task prompts, and README diagrams.
- `TREE.md` — the full file-by-file map, if more detail is needed.

## Commands

From `apps/inkwell/package.json` and `just/inkwell.just` (invoked as `just inkwell <recipe>` from the repo root):

- `just inkwell run` — boot the app on `:4501`.
- `just inkwell dev` — boot with reload-on-save.
- `just inkwell test` — run `bun test apps/inkwell/server.test.ts` (the 30-test suite the factory's test phase runs).

Sandbox and factory orchestration commands (`just sbx ...`, `just adw ...`, `just obs ...`) exist too — see `README.md` and `TREE.md` for the full command surface.
