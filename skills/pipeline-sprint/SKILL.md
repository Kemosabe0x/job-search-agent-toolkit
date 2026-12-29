---
name: pipeline-sprint
description: Analyze the entire job-pipeline Google Sheet, optionally sync email statuses and manual updates, score every unapplied role by ROI (0-100), and output a complete targeted submission board plus the full unapplied backlog ranked highest ROI to lowest. Use when planning a daily or catch-up application sprint, reconciling job statuses, or prioritizing the backlog.
---

# Pipeline Sprint

Produce a complete, ROI-ranked action plan across your **entire** job pipeline spreadsheet (`<GOOGLE_SHEET_ID>`) so you always work the highest-return applications first and see every remaining unapplied role below them.

## Key Paths
- Google Sheet ID: `<GOOGLE_SHEET_ID>` (`Pipeline!A1:Q500`)
- Scorer script: `scripts/score_pipeline.py`
- Handoff output (morning runs only): `02_Company_Research/_daily_sniper_queue.json`

## Workflow
1. **Gmail Status Sync (optional/morning runs):** Search `<YOUR_EMAIL>` for application confirmations, interview invites, and rejections, updating `Status` and `Next_Action_Date` via narrow-cell updates.
2. **Manual Status Reconciliation:** Apply any corrections the user states in chat before scoring.
3. **Run Full-Pipeline ROI Scorer:**
   ```bash
   python3 scripts/score_pipeline.py --tsv /tmp/pipeline_sprint.tsv
   ```
   - Add `--write-handoff` during morning runs to emit `02_Company_Research/_daily_sniper_queue.json` for a downstream Sniper Kit Builder automation.
   - Omit `--include-followups` by default so overdue `Applied` rows stay passively monitored via email.
4. **Present Sections A–D in Full (Zero Truncation on Backlog):**
   - **A. Active Interviews & Finish-Line Blockers**
   - **B. Ready-to-Submit Sniper Kits**
   - **C. Next Recommended Targets** (Top 3 Blast Lane + Top 5 Sniper Lane)
   - **D. Full Unapplied Backlog** ranked Highest ROI → Lowest ROI (`Sniper Next`, `Blast (Commercial PDF)`, `Blast (Debt PDF)`, `Verify Live -> Blast`, `Verify Live -> Sniper?`, `Skip / Archive (Fit 3)`).

## ROI Scoring Rubric (0–100)
- **Fit Score (0–40):** Fit 5 = 40, Fit 4 = 28, Fit 3 = 10
- **Comp Upside (0–25):** Effective OTE (`OTE_Max`, else `OTE_Min`, else `Base_Min * 1.8`): `$200k+` = 25, `$160k+` = 20, `$130k+` = 15, `$100k+` = 10, undisclosed = 8
- **Freshness (0–20):** `<=2d` = 20, `<=5d` = 16, `<=10d` = 11, `<=18d` = 6, `>18d` = 2
- **Work Mode (0–10):** Remote = 10, Hybrid = 8, On-site = 6
- **Domain/Hook Bonus (0–5):** AI/LLM/MCP/Fintech/Credit/Debt/API/Builder hook = 5, else 3
