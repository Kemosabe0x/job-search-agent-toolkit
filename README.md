# job-search-agent-toolkit (`job-search-os` v2.0.0)

A unified, zero-PII Antigravity plugin and CLI toolkit for running an end-to-end, AI-assisted job search. Combines config-driven onboarding, a deterministic **0–100 ROI pipeline scorer** (with Commercial AI, CX/Tech Support, and Debt/Financial Closing lane support), a **voice-audited single-column ATS resume & cover letter renderer**, unified voice/length linting, dual-synced Google Sheets/Excel tracking, interview prep, and a deterministic offer & commute calculator.

> **Research, score, and draft only.** This toolkit never creates ATS accounts, submits applications, or sends outreach emails automatically.

## Architecture

```mermaid
flowchart LR
    A["Intake / Config<br/>(job_os.config.json)"] --> B["Pipeline Sprint<br/>(sync_pipeline.py + score_pipeline.py)"]
    B --> C["Sprint Board +<br/>_daily_sniper_queue.json"]
    C --> D["Job Application Kit<br/>(build_resume.py + build_cover_letter.py)"]
    D --> E["Outreach & Interview Prep<br/>(voice_audit.py)"]
    E --> F["Offer Comp Model<br/>(compare_offers.py)"]
```

## What's Included

### Skills (`skills/`)
- **`job-os-intake`** — 5-phase guided onboarding wizard for workspace config, master resume profiles, voice & workplace calibration, cloud/mailbox setup, and smoke testing.
- **`job-application-kit`** — Live ATS posting verification, named hiring-manager discovery, grounded dossier creation, tailored 1-page ATS resume & cover letter generation, and draft outreach.
- **`pipeline-sprint`** — Lane-filtered role discovery, exclusion filtering, deterministic 0–100 ROI scoring (`score_pipeline.py`), daily Sniper vs. Blast queue generation, and Google Sheets/Excel dual sync (`sync_pipeline.py`).
- **`interview-prep`** — Grounded, voice-audited interview prep packs mapped to master profile facts and optional workplace assessments.
- **`outreach-followup`** — Voice- and length-audited cold emails (`--max-words 100`), follow-ups (`--max-words 75`), and LinkedIn notes (`--max-chars 250`) routed to your configured mailbox provider (`gmail`, `outlook`, `imap_smtp`, or `draft_files_only`).
- **`offer-comp-model`** — Deterministic side-by-side offer, equity, commute, and net Year-1 comparison (`compare_offers.py`) plus voice-audited negotiation scripts.

### Scripts (`scripts/`)
- **`init_workspace.py`** — Non-destructive workspace scaffolder generating directories, starter voice templates, and `job_os.config.json`.
- **`sync_pipeline.py`** — Stdlib-only dual-sync tool keeping local `00_Master_Job_Pipeline.xlsx` and Google Sheets in sync (`status`, `pull`, `push`, `sync`, `--dry-run`).
- **`score_pipeline.py`** — Config-driven 0–100 ROI scorer with Commercial AI, CX/Tech Support (no 1.8x OTE inflation on base-only roles), and Debt/Financial Closing routing plus enriched `_daily_sniper_queue.json` handoff.
- **`voice_audit.py`** — Unified anti-AI & voice linter (CLI + importable module) supporting `.json`, `.md`, `.txt`, `--text`, stdin (`-`), `--max-words`, and `--max-chars`.
- **`build_resume.py`** — Config-driven, cross-platform 1-page ATS `.docx` (0-table single-column default) & Headless Chrome `.pdf` renderer with `voice_audit.py` gating and `pypdf` verification.
- **`build_cover_letter.py`** — Matching 1-page `.docx` & `.pdf` cover letter builder with `voice_audit.py` gating and `pypdf` verification.
- **`compare_offers.py`** — Deterministic offer compensation, equity (0x illiquid vs 1x vs 2x), and transit-preset commute modeler with optional `--config` (`candidate.location`).
- **`install_plugin.py`** — Clean plugin payload sync tool (`--dry-run` supported) that excludes `.git/`, `.agents/`, `tests/`, `PLAN.md`, `__pycache__/`, and OS files.

### Templates, Rules & Examples
- `plugin.json` & `assets/logo.svg` — Antigravity plugin manifest (`v2.0.0`) and icon.
- `rules/AGENTS.md` — Plugin-level operating guardrails.
- `templates/` — `job_os.config.schema.json`, `pipeline_schema.json`, `profile.schema.json`, `voice_profile.template.md`, `voice_rules.default.json`.
- `examples/` — Sanitized sample profile, override, voice profile, and `pipeline_sample.tsv`.
- `automations/` — Example chained daily cron sidecar templates.
- `tests/` — Pytest suites covering PII/path hygiene, `voice_audit.py`, `score_pipeline.py`, `compare_offers.py`, and `install_plugin.py`.

## Quick Start

### Requirements
- Python 3.11+ (stdlib-only for scoring, syncing, voice linting, offer modeling, and plugin installation)
- Optional for PDF verification in `build_resume.py` / `build_cover_letter.py`: `pypdf` (`pip install pypdf`)
- Google Chrome / Chromium (for headless PDF rendering)

### 1. Score the sample pipeline
```bash
python3 scripts/score_pipeline.py \
  --tsv examples/pipeline_sample.tsv \
  --today 2026-12-29
```

### 2. Build a tailored 1-page single-column resume (`.docx` + `.pdf`)
```bash
python3 scripts/build_resume.py \
  --profile examples/candidate_profile.example.json \
  --override examples/resume_override.example.json \
  --out-prefix /tmp/alex_rivera_tailored_resume
```

### 3. Audit outreach copy & length limits
```bash
python3 scripts/voice_audit.py --file draft_email.md --max-words 100
printf '%s' "Short note." | python3 scripts/voice_audit.py --file - --max-chars 250
```

### 4. Compare offers deterministically
```bash
python3 scripts/compare_offers.py \
  --config path/to/job_os.config.json \
  --offers offers.json \
  --out Offer_Comparison.md
```

### 5. Install or sync the plugin payload
```bash
python3 -B scripts/install_plugin.py --dry-run
python3 -B scripts/install_plugin.py
```

## Validation & Tests

```bash
PYTHONDONTWRITEBYTECODE=1 pytest -q
agy plugin validate --json .
```

## License
MIT License. See [LICENSE](LICENSE).
