# job-search-agent-toolkit

An agentic job-search and application toolkit designed for high-velocity sales and technical GTM candidates. Combines a deterministic **0–100 ROI pipeline scorer**, a **voice-audited single-column ATS resume renderer** (0-table `.docx` + 1-page `pypdf`-verified PDF), reusable agent **skills**, and chained daily **cron automations** with strict human-in-the-loop guardrails.

> **Research, score, and draft only.** This toolkit never creates accounts, submits applications, or sends outreach emails automatically.

## Architecture

```mermaid
flowchart LR
    A["8:15 AM Job Sweep<br/>(Gmail Sync + ATS API Verify)"] --> B["score_pipeline.py<br/>(0-100 ROI Scorer)"]
    B --> C["Full Sprint Board<br/>(Active, Ready, Blast, Sniper, Backlog)"]
    B --> D["_daily_sniper_queue.json<br/>(Local Handoff Contract)"]
    D --> E["8:35 AM Sniper Kit Builder<br/>(Fresh Session, Up to 5 Kits/Day)"]
    E --> F["build_resume.py<br/>(Voice Audit + 0-Table DOCX + 1p PDF)"]
    F --> G["8:45 AM Human Sprint<br/>(Review, Submit & Send Outreach)"]
```

## Key Features

- **Deterministic 0–100 ROI Pipeline Scorer (`scripts/score_pipeline.py`):**
  - Scores every unapplied role across Fit (`0–40`), Comp Upside (`0–25`), Freshness (`0–20`), Work Mode (`0–10`), and Domain/Hook bonus (`0–5`).
  - Separates **Blast Lane** (fast Master PDF submission, including Debt/Financial Closing roles) from **Sniper Lane** (fresh `<=14d`, high-signal AI/NYC/high-OTE roles worth custom tailoring).
  - Tags stale roles cleanly (`Verify Live -> Blast`, `Verify Live -> Sniper?`, or `Skip / Archive (Fit 3)`) with **zero truncation** on the remaining backlog.
  - Emits `_daily_sniper_queue.json` to hand off exact Sniper picks to a downstream kit-builder automation.
- **Voice-Audited Single-Column ATS Resume Builder (`scripts/build_resume.py`):**
  - Deep-merges compact `resume_override.json` patches (by role `id` or index) onto a canonical base profile JSON.
  - Outputs a **linear single-column OOXML `.docx` with zero `<w:tbl>` layout tables** and a matching **Headless Chrome PDF**.
  - Enforces a built-in **Strict Voice Audit** (`audit_voice`) blocking em-dashes, AI contrast templates, and banned buzzwords unless `--allow-voice-warnings` is explicitly passed.
  - Automatically retries once with a compact CSS density tier if content overflows 1 page, then verifies **`pages == 1` and `>= 500` extracted characters via `pypdf`**.
  - Includes transparent local fallback if cloud-synced profile stubs are marked `dataless` (macOS FileProvider) or missing.
- **Reusable Agent Skills (`skills/`):**
  - `job-application-kit/SKILL.md`: Live ATS verification, max-4-search hiring-manager discovery, grounded dossier creation, tailored resume generation, and final voice audit.
  - `pipeline-sprint/SKILL.md`: Full-pipeline reconciliation, ROI scoring, and untruncated sprint board generation.
  - `interview-prep/SKILL.md`: Stage-specific interview prep (`Recruiter Screen`, `Hiring Manager`, `Mock Discovery / Demo`, `Final`) with hydration-safe dossier loading and `scripts/check_voice.py` verification.
  - `outreach-followup/SKILL.md`: Draft-only cold hiring-manager outreach, post-interview thank-you notes, and targeted follow-up bumps gated by `scripts/audit_outreach.py`.
  - `offer-comp-model/SKILL.md`: Apples-to-apples Year-1 cash, commute cost/time, equity realism, and red-flag modeling via `scripts/compare_offers.py` with voice-audited counter-offer scripts.
- **Chained Cron Automation Examples (`automations/`):**
  - Sanitized sidecar configs demonstrating the 8:15 AM -> 8:35 AM handoff pattern with scoped, non-wildcard `agent_permissions`.

## Quick Start

### Requirements
- Python 3.10+ with `pypdf` (`pip install pypdf`)
- Google Chrome (for headless PDF rendering)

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

Pass `--layout two-column` if you prefer the legacy side-by-side layout, or `--allow-voice-warnings` to bypass strict voice-audit failures during drafting.

### 3. Compare offers & run the voice-audit gate
```bash
python3 scripts/compare_offers.py \
  --input examples/offers_sample.json \
  --out-md /tmp/offer_comparison.md \
  --home-base "Metro Area"

python3 scripts/audit_outreach.py /tmp/offer_comparison.md
python3 scripts/check_voice.py /tmp/offer_comparison.md
```

## Repository Structure

```text
job-search-agent-toolkit/
├── README.md
├── LICENSE
├── .gitignore
├── scripts/
│   ├── audit_outreach.py            # Voice-ban & word/char limit gate for outreach drafts
│   ├── build_resume.py              # Single-column ATS DOCX/PDF builder + voice audit
│   ├── check_voice.py               # Voice-ban checker for interview prep docs
│   ├── compare_offers.py            # Year-1 cash, commute, equity & risk calculator
│   └── score_pipeline.py            # 0-100 ROI pipeline scorer + handoff generator
├── skills/
│   ├── interview-prep/
│   │   └── SKILL.md                 # Stage-specific grounded interview prep runbook
│   ├── job-application-kit/
│   │   └── SKILL.md                 # End-to-end dossier & tailored kit runbook
│   ├── offer-comp-model/
│   │   └── SKILL.md                 # Offer comparison & negotiation script runbook
│   ├── outreach-followup/
│   │   └── SKILL.md                 # Draft-only cold outreach, thank-you & bump runbook
│   └── pipeline-sprint/
│       └── SKILL.md                 # Full-pipeline sprint & ROI ranking runbook
├── automations/
│   ├── daily-job-sweep.sidecar.example.json
│   └── daily-sniper-kit-builder.sidecar.example.json
└── examples/
    ├── candidate_profile.example.json
    ├── offers_sample.json
    ├── resume_override.example.json
    ├── voice_profile.example.md
    └── pipeline_sample.tsv
```

## Customizing for Your Search
1. Copy `examples/candidate_profile.example.json` and `examples/voice_profile.example.md` into your private workspace (keep personal contact details and real dossiers out of public Git).
2. Configure your spreadsheet/ATS constants inside the automation templates in `automations/`.
3. Review every generated dossier, resume, and `[Inferred Pattern]` email before submitting or sending.

## License
MIT License. See [LICENSE](LICENSE).
