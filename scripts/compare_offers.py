#!/usr/bin/env python3
"""Compare 1+ sales offers on Year-1 cash, commute impact, equity realism, and risk."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

# Default round-trip daily commute assumptions (override per offer as needed).
COMMUTE_DEFAULTS: dict[str, tuple[float, float]] = {
    "bus": (12.00, 1.25),    # Transit bus + local transfer
    "ferry": (22.00, 0.90),  # Commuter ferry
    "rail": (11.50, 1.35),   # Commuter rail / light rail
}


def fmt_usd(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.0f}"


def compute_offer(raw: dict[str, Any]) -> dict[str, Any]:
    company = str(raw.get("company", "Unknown"))
    role = str(raw.get("role", "Account Executive"))
    base = float(raw["base"])
    ote = float(raw["ote"])
    variable = max(0.0, ote - base)
    base_pct = (base / ote * 100.0) if ote > 0 else 100.0
    var_pct = 100.0 - base_pct

    ramp_months = int(raw.get("ramp_months", 0))
    ramp_months = max(0, min(12, ramp_months))
    draw_type = str(raw.get("draw_type", "none")).lower()
    draw_pct = float(raw.get("draw_pct", 0.0))
    signing_bonus = float(raw.get("signing_bonus", 0.0))
    accelerator_rate = float(raw.get("accelerator_rate", 1.5))
    commission_capped = bool(raw.get("commission_capped", False))
    clawback_days = raw.get("clawback_days")
    working_weeks = int(raw.get("working_weeks_per_year", 48))

    work_mode = str(raw.get("work_mode", "Remote"))
    office_days = int(raw.get("office_days_per_week", 0))
    if work_mode.lower() == "remote":
        office_days = 0
    commute_mode = str(raw.get("commute_mode", "bus")).lower()

    default_cost, default_hours = COMMUTE_DEFAULTS.get(commute_mode, COMMUTE_DEFAULTS["bus"])
    daily_cost = float(raw.get("daily_commute_cost", default_cost)) if office_days > 0 else 0.0
    daily_hours = float(raw.get("daily_commute_hours", default_hours)) if office_days > 0 else 0.0

    weekly_commute_hours = office_days * daily_hours
    annual_commute_hours = weekly_commute_hours * working_weeks
    annual_commute_cost = office_days * working_weeks * daily_cost

    monthly_var = variable / 12.0

    # Conservative: 70% attainment + non-recoverable ramp draw floor when applicable.
    if draw_type == "non-recoverable" and draw_pct > 0 and ramp_months > 0:
        ramp_monthly_var = max(0.70, draw_pct) * monthly_var
    else:
        ramp_monthly_var = 0.70 * monthly_var
    cons_var = ramp_months * ramp_monthly_var + (12 - ramp_months) * 0.70 * monthly_var
    cons_gross = base + cons_var + signing_bonus

    # Target: 100% OTE + signing bonus.
    target_gross = base + variable + signing_bonus

    # Upside: 125% attainment with accelerator on the 25% over-quota band (unless capped).
    if commission_capped:
        upside_var = variable
    else:
        upside_var = variable * (1.0 + 0.25 * accelerator_rate)
    upside_gross = base + upside_var + signing_bonus

    cons_net = cons_gross - annual_commute_cost
    target_net = target_gross - annual_commute_cost
    upside_net = upside_gross - annual_commute_cost

    total_annual_hours = (working_weeks * 40.0) + annual_commute_hours
    eff_hourly_target = target_net / total_annual_hours if total_annual_hours > 0 else 0.0

    equity = raw.get("equity") or {}
    eq_type = str(equity.get("type", "None"))
    eq_nominal = float(equity.get("nominal_total", 0.0))
    eq_vest_years = int(equity.get("vest_years", 4))
    eq_cliff_months = int(equity.get("cliff_months", 12))
    eq_strike_notes = str(
        equity.get("strike_tax_notes", "Verify 409A strike, preferred price, and exercise window.")
    )
    eq_year1_nominal = (
        (eq_nominal / eq_vest_years) if eq_vest_years > 0 and eq_cliff_months <= 12 else 0.0
    )

    return {
        "company": company,
        "role": role,
        "base": base,
        "variable": variable,
        "ote": ote,
        "split": f"{base_pct:.0f}/{var_pct:.0f}",
        "ramp_months": ramp_months,
        "draw_type": draw_type,
        "draw_pct": draw_pct,
        "signing_bonus": signing_bonus,
        "accelerator_rate": accelerator_rate,
        "commission_capped": commission_capped,
        "clawback_days": clawback_days,
        "work_mode": work_mode,
        "office_days": office_days,
        "commute_mode": commute_mode if office_days > 0 else "none",
        "working_weeks": working_weeks,
        "weekly_commute_hours": weekly_commute_hours,
        "annual_commute_hours": annual_commute_hours,
        "annual_commute_cost": annual_commute_cost,
        "cons_gross": cons_gross,
        "target_gross": target_gross,
        "upside_gross": upside_gross,
        "cons_net": cons_net,
        "target_net": target_net,
        "upside_net": upside_net,
        "eff_hourly_target": eff_hourly_target,
        "eq_type": eq_type,
        "eq_nominal": eq_nominal,
        "eq_vest_years": eq_vest_years,
        "eq_cliff_months": eq_cliff_months,
        "eq_year1_nominal": eq_year1_nominal,
        "eq_strike_notes": eq_strike_notes,
        "benefits_notes": str(
            raw.get("benefits_notes", "Confirm 401(k) match, medical, PTO, and WFH stipend.")
        ),
        "avg_rep_attainment_pct": raw.get("avg_rep_attainment_pct"),
        "inbound_pct": raw.get("inbound_pct"),
    }


def render_markdown(title: str, offers: list[dict[str, Any]], home_base: str) -> str:
    lines: list[str] = [
        f"# {title}",
        "",
        f"**Home Base:** {home_base} (commute modeled at 48 working weeks/year unless overridden).",
        "**Rule:** Paper equity is separated from guaranteed cash and OTE.",
        "",
        "## 1. Offer Snapshot & Structure",
        "",
        "| Company & Role | Base | Variable | OTE (Split) | Ramp & Draw | Signing Bonus | Work Mode |",
        "| :--- | :---: | :---: | :---: | :--- | :---: | :--- |",
    ]

    for o in offers:
        draw_label = (
            f"{o['ramp_months']} mo, {o['draw_pct']*100:.0f}% {o['draw_type']}"
            if o["ramp_months"] > 0 and o["draw_type"] != "none"
            else "None stated"
        )
        mode_label = (
            "Remote (0 days)"
            if o["office_days"] == 0
            else f"{o['work_mode']} ({o['office_days']}x/wk, {o['commute_mode']})"
        )
        lines.append(
            f"| {o['company']} ({o['role']}) | {fmt_usd(o['base'])} | {fmt_usd(o['variable'])} | "
            f"{fmt_usd(o['ote'])} ({o['split']}) | {draw_label} | {fmt_usd(o['signing_bonus'])} | {mode_label} |"
        )

    lines.extend(
        [
            "",
            "## 2. Year-1 Cash Scenarios (Gross vs. Net After Commute)",
            "",
            "| Company | Conservative Gross (70%) | Target Gross (100%) | Upside Gross (125%) | Commute Cost/Yr | Commute Hrs (Wk / Yr) | Net Target Cash | Eff. Hourly (Target Net) |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )

    for o in offers:
        lines.append(
            f"| {o['company']} | {fmt_usd(o['cons_gross'])} | {fmt_usd(o['target_gross'])} | "
            f"{fmt_usd(o['upside_gross'])} | {fmt_usd(o['annual_commute_cost'])} | "
            f"{o['weekly_commute_hours']:.2f} / {o['annual_commute_hours']:.0f} | "
            f"{fmt_usd(o['target_net'])} | {fmt_usd(o['eff_hourly_target'])}/hr |"
        )

    lines.extend(
        [
            "",
            "| Company | Net Conservative (70%) | Net Target (100%) | Net Upside (125%) |",
            "| :--- | :---: | :---: | :---: |",
        ]
    )
    for o in offers:
        lines.append(
            f"| {o['company']} | {fmt_usd(o['cons_net'])} | {fmt_usd(o['target_net'])} | {fmt_usd(o['upside_net'])} |"
        )

    lines.extend(
        [
            "",
            "## 3. Equity Realism Check (Separate from Guaranteed Cash)",
            "",
            "| Company | Type | Nominal Total | Vesting / Cliff | Year-1 Nominal Vest | Strike & Tax Notes |",
            "| :--- | :--- | :---: | :---: | :---: | :--- |",
        ]
    )
    for o in offers:
        vest_label = (
            f"{o['eq_vest_years']}-yr vest / {o['eq_cliff_months']}-mo cliff"
            if o["eq_nominal"] > 0
            else "N/A"
        )
        lines.append(
            f"| {o['company']} | {o['eq_type']} | {fmt_usd(o['eq_nominal'])} | "
            f"{vest_label} | {fmt_usd(o['eq_year1_nominal'])} | {o['eq_strike_notes']} |"
        )

    lines.extend(
        [
            "",
            "## 4. Red-Flag & Due-Diligence Checklist",
            "",
            "| Company | Commission Cap | Clawback | Draw Type | Avg Rep Attainment | Inbound Split | Benefits Notes |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )
    for o in offers:
        cap_label = (
            "CAPPED (Risk)"
            if o["commission_capped"]
            else f"Uncapped ({o['accelerator_rate']:.2f}x accel)"
        )
        claw_label = (
            f"{o['clawback_days']} days"
            if o["clawback_days"] not in (None, 0)
            else "Verify in comp plan"
        )
        att_label = (
            f"{o['avg_rep_attainment_pct']}%"
            if o["avg_rep_attainment_pct"] is not None
            else "Ask before signing"
        )
        inb_label = f"{o['inbound_pct']}%" if o["inbound_pct"] is not None else "Ask before signing"
        lines.append(
            f"| {o['company']} | {cap_label} | {claw_label} | {o['draw_type']} | {att_label} | {inb_label} | {o['benefits_notes']} |"
        )

    lines.extend(
        [
            "",
            "### Questions to Confirm Before Signing",
            "1. What percentage of active reps in this segment hit 100%+ of quota over the last two quarters?",
            "2. Is the ramp draw non-recoverable, or can early shortfalls carry forward against future commission?",
            "3. What is the exact commission cap (if any), accelerator threshold, and clawback trigger on churn?",
            "4. What share of closed-won deals comes from SDR/inbound handoffs vs. self-sourced outbound?",
            "5. For private equity grants: what is the current 409A strike price, last preferred share price, and post-termination exercise window?",
            "",
        ]
    )

    return "\n".join(lines)


def write_csv(path: Path, offers: list[dict[str, Any]]) -> None:
    if not offers:
        return
    fieldnames = list(offers[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(offers)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Compare sales offers and write Markdown/CSV models.")
    parser.add_argument("--input", required=True, help="JSON file containing a list of offer objects")
    parser.add_argument("--out-md", required=True, help="Output Markdown path")
    parser.add_argument("--out-csv", default=None, help="Optional output CSV path")
    parser.add_argument("--title", default="Offer & Comp Comparison Model", help="Markdown H1 title")
    parser.add_argument("--home-base", default="Metro Area", help="Candidate home base label")
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"ERROR: input file not found: {input_path}", file=sys.stderr)
        return 2

    raw_data = json.loads(input_path.read_text(encoding="utf-8"))
    if isinstance(raw_data, dict):
        raw_offers = [raw_data]
    elif isinstance(raw_data, list) and raw_data:
        raw_offers = raw_data
    else:
        print("ERROR: input JSON must be an offer object or non-empty list of offer objects.", file=sys.stderr)
        return 2

    computed = [compute_offer(item) for item in raw_offers]
    out_md = Path(args.out_md)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_markdown(args.title, computed, args.home_base), encoding="utf-8")
    print(f"Wrote Markdown model: {out_md}")

    if args.out_csv:
        out_csv = Path(args.out_csv)
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        write_csv(out_csv, computed)
        print(f"Wrote CSV model: {out_csv}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
