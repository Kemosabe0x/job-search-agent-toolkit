# PLAN: job-search-agent-toolkit v2.0 (Unified Antigravity Plugin)

## Objective
Consolidate the GitHub repo (`Kemosabe0x/job-search-agent-toolkit`), the newer config-driven local plugin (`~/.gemini/config/plugins/job-search-os`), and workspace script improvements into a single Git-tracked, zero-PII, test-backed Antigravity plugin (`v2.0.0`). Defer live Headless Chrome PDF rendering verification, Cover Letter Studio (`cover_letter_studio.py` / `studio.html`), and cover letter generator updates to a follow-up PR (`v2.1`).

## Fixed Decisions
- Runtime: Python 3.11+ stdlib-only for all scripts except `build_resume.py`, `build_cover_letter.py`, and `score_pipeline.py` (which optionally use `pypdf` for PDF inspection and must degrade gracefully or resolve via `.venv`/PATH without hardcoded Homebrew Python shebangs).
- Verification: `PYTHONDONTWRITEBYTECODE=1 pytest -q` (enforced via `.agents/proof_cmd`) + `agy plugin validate --json .` (must exit 0 with 0 errors and 0 notes; 0 findings on installed payload).
- Security & PII boundary: Zero personal names, emails (other than `@example.com`/`@example.org`/`@example.net`), phone numbers, home paths (`<HOME>/...`), cloud-sync paths, private mesh domains, or real Google Drive/Sheet IDs anywhere in the repo — including `examples/`, `automations/`, `PLAN.md`, and `tests/`.
- Safety: Never run `git push`, never modify private data inside `<private-workspace>` during Phases 1–2, never loosen assertions or voice rules.

## Target File Structure
- `plugin.json` — Valid Antigravity plugin manifest referencing `"logo": "assets/logo.svg"`.
- `assets/logo.svg` — Clean minimal SVG icon (clears the `agy plugin validate` note).
- `rules/AGENTS.md` — Plugin-level rules from local plugin (B).
- `templates/` — All 5 schema/template files from (B) (`job_os.config.schema.json`, `voice_rules.default.json`, etc.).
- `skills/` — 6 config-driven skills from (B), upgraded with calculator & voice CLI invocations:
  - `job-os-intake/SKILL.md`
  - `job-application-kit/SKILL.md`
  - `pipeline-sprint/SKILL.md` (wired to `score_pipeline.py` + `sync_pipeline.py`)
  - `interview-prep/SKILL.md` (wired to `voice_audit.py`)
  - `outreach-followup/SKILL.md` (wired to `voice_audit.py --max-words/--max-chars`)
  - `offer-comp-model/SKILL.md` (wired to `compare_offers.py`)
- `scripts/`
  - `init_workspace.py`, `sync_pipeline.py`, `build_resume.py`, `build_cover_letter.py` (from B; remove hardcoded Homebrew Python fallback and resolve via `shutil.which`)
  - `voice_audit.py` (from B + `--max-words`, `--max-chars`, and stdin `-` support merged from `audit_outreach.py:49-78`; retire redundant `check_voice.py` and `audit_outreach.py`)
  - `score_pipeline.py` (v1 base + scrubbed CX-lane, `profile_for`, `resume_track_for`, and enriched handoff from workspace C, driven by `job_os.config.json` with CLI fallbacks for `examples/pipeline_sample.tsv`)
  - `compare_offers.py` (sanitized v1 version from A, with optional `--config` reading `candidate.location`)
  - `install_plugin.py` (cleanly syncs only the plugin payload to `~/.gemini/config/plugins/job-search-os`, stripping `__pycache__/`, excluding `.git/`, `.agents/`, `tests/`, `PLAN.md`, and supporting `--dry-run`)
- `examples/` & `automations/` — Retained from A after verifying zero PII.
- `tests/`
  - `test_no_pii.py` — Scans all tracked files (including `PLAN.md`) for structural PII/path leaks (home paths, cloud-sync paths, private mesh domains, private workspace names, non-example emails, non-fictitious phone numbers, hardcoded Homebrew Python paths).
  - `test_voice_audit.py` — Covers `.json`, `.md`, `--text`, stdin `-`, `--max-words`, `--max-chars`, and violation exit codes.
  - `test_score_pipeline.py` — Covers `examples/pipeline_sample.tsv`, CX lane scoring, config-driven lanes/prefixes, and handoff output using `tmp_path`.
  - `test_compare_offers.py` — Covers `--home-base`, transit presets, and deterministic comp math.
  - `test_install_plugin.py` — Verifies `--dry-run`, payload filtering (no `.git`/`.agents`/`tests`/`__pycache__`), and clean install into `tmp_path`.

## Execution Phases

### Phase 1: Consolidate Plugin, Scripts, & Tests (Single Orchestrator Chat)
1. Port B's plugin files (`plugin.json`, `rules/`, `templates/`, `skills/`, `scripts/`) into this repo and add `assets/logo.svg` + `"logo"` in `plugin.json`.
2. Merge `--max-words`, `--max-chars`, and stdin `-` from `scripts/audit_outreach.py` into `scripts/voice_audit.py`; remove redundant `scripts/check_voice.py` and `scripts/audit_outreach.py`.
3. Port CX-lane and enriched-handoff logic from workspace `score_pipeline.py` into `scripts/score_pipeline.py`, reading lanes/prefixes/sender from `job_os.config.json` (zero PII/hardcoded paths).
4. Wire `skills/pipeline-sprint/SKILL.md`, `skills/offer-comp-model/SKILL.md`, `skills/outreach-followup/SKILL.md`, and `skills/interview-prep/SKILL.md` to invoke the consolidated scripts.
5. Audit `examples/*` and `automations/*` for any PII and scrub if needed.
6. Implement `scripts/install_plugin.py` and all 5 `tests/test_*.py` suites.
7. Update `README.md` to document the unified Antigravity plugin install & CLI workflow.
- **Gate:** `PYTHONDONTWRITEBYTECODE=1 pytest -q` exits 0 AND `agy plugin validate --json .` exits 0 with 0 errors and 0 notes. Paste the last 20 lines of each run.

### Phase 2: Independent Verification (`@verifier`)
1. Invoke `@verifier` (read-only) to audit `scripts/`, `skills/`, `templates/`, `examples/`, `automations/`, and `tests/` against `PLAN.md`.
2. Confirm `git ls-files` has zero cache/OS files, `test_no_pii.py` passes with zero weakened patterns, and all proof commands pass on re-run.
- **Gate:** `@verifier` posts `ACCEPT`.

### Phase 3: Plugin Sync & Workspace (`<private-workspace>`) Deduplication (Human-Approved)
1. Run `python3 -B scripts/install_plugin.py --dry-run`, inspect diff, then install into `~/.gemini/config/plugins/job-search-os` and run `agy plugin validate --json ~/.gemini/config/plugins/job-search-os`.
2. Audit `~/.gemini/config/skills/job-application-kit/`, relocate live fallback profiles, and archive the superseded global skill.
3. In `<private-workspace>`, archive the 4 shadowed folders under `.agents/skills/` (`pipeline-sprint`, `interview-prep`, `outreach-followup`, `offer-comp-model`), update workspace `AGENTS.md` + `.agents/verify.py` to reference the plugin scripts with `--config job_os.config.json`, and run `doctor.py --check-global` to confirm zero shadowing warnings.
- **Gate:** Human review of `git diff` before pushing `v2.0.0` to GitHub.
