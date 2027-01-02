#!/usr/bin/env python3
"""
Deterministic job offer compensation & commute modeler for Job Search OS.

Compares one or more offers across Guaranteed, Conservative, Target, and Upside
Year-1 cash, annualized equity scenarios (0x illiquid vs 1x vs 2x upside),
commute cost & time using configurable transit presets, net Year-1 value, and
effective hourly rate. Optionally reads candidate.location from job_os.config.json.
Stdlib only.
"""

import argparse
import json
import os
import sys

TRANSIT_PRESETS = {
    "remote": {
        "label": "Remote (no commute)",
        "monthly_cost": 0.0,
        "roundtrip_minutes": 0,
        "days_per_week": 0,
    },
    "nyc_subway": {
        "label": "NYC Subway / Local Transit",
        "monthly_cost": 132.0,
        "roundtrip_minutes": 50,
        "days_per_week": 3,
    },
    "nj_transit_bus": {
        "label": "Regional Bus / Light Rail",
        "monthly_cost": 165.0,
        "roundtrip_minutes": 75,
        "days_per_week": 3,
    },
    "commuter_rail": {
        "label": "Commuter Rail",
        "monthly_cost": 320.0,
        "roundtrip_minutes": 100,
        "days_per_week": 3,
    },
    "drive_short": {
        "label": "Drive (Short, <30 min each way)",
        "monthly_cost": 220.0,
        "roundtrip_minutes": 45,
        "days_per_week": 3,
    },
    "drive_long": {
        "label": "Drive (Long, 45+ min each way)",
        "monthly_cost": 480.0,
        "roundtrip_minutes": 105,
        "days_per_week": 3,
    },
    "custom": {
        "label": "Custom",
        "monthly_cost": 0.0,
        "roundtrip_minutes": 0,
        "days_per_week": 0,
    },
}


def _to_float(val, default=0.0):
    if val is None or val == "":
        return float(default)
    return float(val)


def evaluate_offer(offer, home_base=None):
    """Evaluate a single offer dict deterministically."""
    company = str(offer.get("company", "Unknown Company"))
    role_title = str(offer.get("role_title", "Unknown Role"))
    work_mode = str(offer.get("work_mode", "Remote"))

    base_salary = _to_float(offer.get("base_salary"), 0.0)
    if offer.get("ote") is not None:
        variable_target = max(0.0, _to_float(offer.get("ote"), base_salary) - base_salary)
    else:
        variable_target = max(0.0, _to_float(offer.get("variable_target"), 0.0))
    target_ote = base_salary + variable_target

    sign_on_bonus = _to_float(offer.get("sign_on_bonus"), 0.0)
    ramp_guarantee = _to_float(offer.get("ramp_guarantee"), 0.0)
    benefits_annual_value = _to_float(offer.get("benefits_annual_value"), 0.0)

    conservative_attainment = _to_float(offer.get("conservative_attainment"), 0.70)
    target_attainment = _to_float(offer.get("target_attainment"), 1.00)
    upside_attainment = _to_float(offer.get("upside_attainment"), 1.25)

    year1_guaranteed_cash = base_salary + sign_on_bonus + ramp_guarantee
    year1_conservative_cash = base_salary + sign_on_bonus + max(ramp_guarantee, variable_target * conservative_attainment)
    year1_target_cash = base_salary + sign_on_bonus + max(ramp_guarantee, variable_target * target_attainment)
    year1_upside_cash = base_salary + sign_on_bonus + max(ramp_guarantee, variable_target * upside_attainment)

    equity_total_value = _to_float(offer.get("equity_total_value"), 0.0)
    vesting_years = _to_float(offer.get("vesting_years"), 4.0)
    if vesting_years <= 0:
        vesting_years = 4.0
    is_public = bool(offer.get("is_public", False))

    annual_equity_base = equity_total_value / vesting_years
    annual_equity_conservative = annual_equity_base if is_public else 0.0
    annual_equity_upside = annual_equity_base * 2.0

    preset_key = offer.get("transit_preset")
    if not preset_key:
        preset_key = "remote" if "remote" in work_mode.lower() else "custom"
    if preset_key not in TRANSIT_PRESETS:
        raise ValueError(f"Unknown transit_preset: {preset_key!r}. Valid presets: {sorted(TRANSIT_PRESETS)}")
    preset = TRANSIT_PRESETS[preset_key]

    monthly_cost = (
        _to_float(offer["commute_monthly_cost"])
        if offer.get("commute_monthly_cost") is not None
        else float(preset["monthly_cost"])
    )
    roundtrip_minutes = (
        _to_float(offer["commute_roundtrip_minutes"])
        if offer.get("commute_roundtrip_minutes") is not None
        else float(preset["roundtrip_minutes"])
    )
    days_per_week = (
        _to_float(offer["office_days_per_week"])
        if offer.get("office_days_per_week") is not None
        else float(preset["days_per_week"])
    )
    working_weeks = _to_float(offer.get("working_weeks_per_year"), 48.0)

    annual_commute_cost = monthly_cost * 12.0
    annual_commute_hours = round((roundtrip_minutes / 60.0) * days_per_week * working_weeks, 1)

    net_year1_conservative_cash = year1_conservative_cash + benefits_annual_value - annual_commute_cost
    net_year1_target_cash = year1_target_cash + benefits_annual_value - annual_commute_cost
    net_year1_upside_cash = year1_upside_cash + benefits_annual_value - annual_commute_cost
    effective_hourly_target = round(net_year1_target_cash / (2000.0 + annual_commute_hours), 2)

    red_flags = list(offer.get("red_flags") or [])

    return {
        "company": company,
        "role_title": role_title,
        "work_mode": work_mode,
        "home_base": home_base or "",
        "transit_preset": preset_key,
        "base_salary": round(base_salary, 2),
        "variable_target": round(variable_target, 2),
        "target_ote": round(target_ote, 2),
        "sign_on_bonus": round(sign_on_bonus, 2),
        "ramp_guarantee": round(ramp_guarantee, 2),
        "benefits_annual_value": round(benefits_annual_value, 2),
        "year1_guaranteed_cash": round(year1_guaranteed_cash, 2),
        "year1_conservative_cash": round(year1_conservative_cash, 2),
        "year1_target_cash": round(year1_target_cash, 2),
        "year1_upside_cash": round(year1_upside_cash, 2),
        "annual_equity_conservative": round(annual_equity_conservative, 2),
        "annual_equity_base": round(annual_equity_base, 2),
        "annual_equity_upside": round(annual_equity_upside, 2),
        "is_public": is_public,
        "annual_commute_cost": round(annual_commute_cost, 2),
        "annual_commute_hours": annual_commute_hours,
        "net_year1_conservative_cash": round(net_year1_conservative_cash, 2),
        "net_year1_target_cash": round(net_year1_target_cash, 2),
        "net_year1_upside_cash": round(net_year1_upside_cash, 2),
        "effective_hourly_target": effective_hourly_target,
        "red_flags": red_flags,
    }


def _fmt_money(amount):
    return f"${amount:,.0f}"


def render_markdown(results, home_base=None):
    """Render offer evaluation results as Markdown tables."""
    lines = ["# Offer Comparison Model"]
    if home_base:
        lines.append(f"\n**Home Base:** {home_base}")
    lines.append("")

    lines.append("## 1. Cash Scenarios (Year 1)")
    lines.append("| Company | Role | Base | Target OTE | Guaranteed | Conservative | Target | Upside |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in results:
        lines.append(
            f"| {r['company']} | {r['role_title']} | {_fmt_money(r['base_salary'])} | "
            f"{_fmt_money(r['target_ote'])} | {_fmt_money(r['year1_guaranteed_cash'])} | "
            f"{_fmt_money(r['year1_conservative_cash'])} | {_fmt_money(r['year1_target_cash'])} | "
            f"{_fmt_money(r['year1_upside_cash'])} |"
        )
    lines.append("")

    lines.append("## 2. Commute & Net Year-1 Value")
    lines.append("| Company | Mode | Preset | Commute $/yr | Commute hrs/yr | Net Conservative | Net Target | Net Upside | Eff. $/hr |")
    lines.append("| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in results:
        lines.append(
            f"| {r['company']} | {r['work_mode']} | `{r['transit_preset']}` | "
            f"{_fmt_money(r['annual_commute_cost'])} | {r['annual_commute_hours']:.1f} | "
            f"{_fmt_money(r['net_year1_conservative_cash'])} | {_fmt_money(r['net_year1_target_cash'])} | "
            f"{_fmt_money(r['net_year1_upside_cash'])} | ${r['effective_hourly_target']:,.2f} |"
        )
    lines.append("")

    lines.append("## 3. Annualized Equity Scenarios")
    lines.append("| Company | Liquidity | Conservative / yr | Base (1x) / yr | Upside (2x) / yr |")
    lines.append("| :--- | :---: | :---: | :---: | :---: |")
    for r in results:
        liq = "Public" if r["is_public"] else "Private (illiquid)"
        lines.append(
            f"| {r['company']} | {liq} | {_fmt_money(r['annual_equity_conservative'])} | "
            f"{_fmt_money(r['annual_equity_base'])} | {_fmt_money(r['annual_equity_upside'])} |"
        )
    lines.append("")

    lines.append("## 4. Red Flags & Items to Clarify")
    any_flags = False
    for r in results:
        if r["red_flags"]:
            any_flags = True
            lines.append(f"### {r['company']} ({r['role_title']})")
            for flag in r["red_flags"]:
                lines.append(f"- {flag}")
    if not any_flags:
        lines.append("None flagged.")
    lines.append("")

    return "\n".join(lines)


def _load_home_base_from_config(config_path):
    if not config_path or not os.path.isfile(config_path):
        return None
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return (cfg.get("candidate") or {}).get("location") or None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Model and compare job offers deterministically.")
    parser.add_argument("--offers", required=True, help="Path to JSON file (list of offers or {'offers': [...]})")
    parser.add_argument("--config", default=None, help="Optional path to job_os.config.json (reads candidate.location)")
    parser.add_argument("--home-base", default=None, help="Override home location label")
    parser.add_argument("--out", default=None, help="Optional output path for Markdown report")
    parser.add_argument("--json", action="store_true", help="Print JSON results instead of Markdown")
    args = parser.parse_args(argv)

    with open(args.offers, "r", encoding="utf-8") as f:
        raw = json.load(f)
    offers = raw["offers"] if isinstance(raw, dict) else raw
    if not isinstance(offers, list) or not offers:
        print("Error: --offers JSON must contain a non-empty list of offer objects.", file=sys.stderr)
        return 2

    home_base = args.home_base or _load_home_base_from_config(args.config)
    results = [evaluate_offer(item, home_base=home_base) for item in offers]
    markdown = render_markdown(results, home_base=home_base)

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(markdown)

    if args.json:
        print(json.dumps({"home_base": home_base, "offers": results}, indent=2))
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
