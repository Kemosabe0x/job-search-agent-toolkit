# Job Search OS Guardrails

1. **Workspace config first:** Read `<workspace>/job_os.config.json` before executing any job-search skill. If it does not exist, run or offer `job-os-intake` to scaffold the workspace first.
2. **100% grounded claims:** Read the user's canonical resume profile JSON (and `01_Resumes/` files if available) before drafting or editing resumes, cover letters, dossiers, interview answers, or negotiation scripts. Never invent employers, dates, metrics, certifications, or tool experience. Flag real skill gaps honestly with a grounded pivot.
3. **Strict voice enforcement:** Read the user's `voice_profile.md` and run `scripts/voice_audit.py` against `voice_rules.json` on all generated resumes, cover letters, outreach emails, LinkedIn notes, ATS answers, and scripted interview responses. Rewrite violations before saving or presenting final copy.
4. **Draft-only and human-in-the-loop:** Never create ATS accounts, never submit job applications, and never send emails without explicit per-message user confirmation. Always create drafts (or local `.md`/`.eml` files) instead.
5. **Live verification required:** Fetch or read the exact live ATS posting URL before scoring a role, writing a dossier, or tailoring a resume. If a fetch fails, stop and ask the user to paste the job description rather than guessing.
6. **Zero plaintext secrets:** Never store passwords, API keys, or OAuth tokens in `job_os.config.json` or any workspace markdown/JSON file. Reference environment variable names or OS keychain entries only.
