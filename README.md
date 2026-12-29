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

## Repository Structure

```text
job-search-agent-toolkit/
├── README.md
├── LICENSE
├── .gitignore
├── scripts/
│   ├── build_resume.py              # Single-column ATS DOCX/PDF builder + voice audit
│   └── score_pipeline.py            # 0-100 ROI pipeline scorer + handoff generator
├── skills/
│   ├── job-application-kit/
│   │   └── SKILL.md                 # End-to-end dossier & tailored kit runbook
│   └── pipeline-sprint/
│       └── SKILL.md                 # Full-pipeline sprint & ROI ranking runbook
├── automations/
│   ├── daily-job-sweep.sidecar.example.json
│   └── daily-sniper-kit-builder.sidecar.example.json
└── examples/
    ├── candidate_profile.example.json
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
