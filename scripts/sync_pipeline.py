#!/usr/bin/env python3
"""
Stdlib-only dual-sync tool between local 00_Master_Job_Pipeline.xlsx and Google Sheets.

Reads cloud.pipeline from job_os.config.json.
- Local .xlsx reading uses zipfile + xml.etree.ElementTree (no openpyxl required).
- Google Sheets reading/writing/exporting uses the `gsheets` CLI (honoring AGY_ACCOUNT).
- Treats Location_Verified and NJ_NY_Verified as interchangeable column H aliases.

Directions:
  status  Read-only diff report comparing local .xlsx vs Google Sheets.
  pull    Export live Google Sheet directly to local .xlsx (preserves formulas & formatting).
  push    Append/update new or changed local Pipeline rows to Google Sheets by Job_Key.
  sync    Push local-only/changed Pipeline rows, then pull recalculated workbook back.
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "docrel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}

HEADER_ALIASES = {
    "NJ_NY_Verified": "Location_Verified",
}

DATE_COLUMNS = {"Date_Found", "Date_Posted", "Next_Action_Date"}
EXCEL_EPOCH = datetime.date(1899, 12, 30)


def _norm_val(v, col_name=""):
    """Normalize numeric/currency/Excel-date formatting differences for diff comparison."""
    s = str(v).strip()
    if not s:
        return ""
    if col_name in DATE_COLUMNS and re.fullmatch(r"\d+(\.0+)?", s):
        days = int(float(s))
        if 30000 <= days <= 80000:
            return (EXCEL_EPOCH + datetime.timedelta(days=days)).isoformat()
    stripped = s.replace("$", "").replace(",", "")
    if re.fullmatch(r"-?\d+(\.0+)?", stripped):
        return str(int(float(stripped)))
    return s


def _col_letters_to_index(letters):
    idx = 0
    for ch in letters.upper():
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(idx - 1, 0)


def _split_cell_ref(ref):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    if not m:
        return 0, 0
    return _col_letters_to_index(m.group(1)), int(m.group(2))


def _load_shared_strings(zf):
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    strings = []
    for si in root.findall("main:si", NS):
        parts = [t.text or "" for t in si.findall(".//main:t", NS)]
        strings.append("".join(parts))
    return strings


def read_xlsx_sheet(xlsx_path, sheet_name="Pipeline"):
    """Read rows from a named sheet in an .xlsx file using Python stdlib only."""
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {}
        for rel in rels_root.findall("rel:Relationship", NS):
            rid_to_target[rel.attrib["Id"]] = rel.attrib["Target"].lstrip("/")

        target_path = None
        for sheet in wb_root.findall(".//main:sheet", NS):
            if sheet.attrib.get("name") == sheet_name:
                rid = sheet.attrib.get(f"{{{NS['docrel']}}}id")
                target = rid_to_target.get(rid, "")
                if target and not target.startswith("xl/"):
                    target = f"xl/{target}"
                target_path = target
                break

        if not target_path or target_path not in zf.namelist():
            raise ValueError(f"Sheet '{sheet_name}' not found in {xlsx_path}")

        shared = _load_shared_strings(zf)
        ws_root = ET.fromstring(zf.read(target_path))
        rows_map = {}
        max_col = 0
        for row_el in ws_root.findall(".//main:sheetData/main:row", NS):
            row_num = int(row_el.attrib.get("r", "0"))
            cells = {}
            for c_el in row_el.findall("main:c", NS):
                ref = c_el.attrib.get("r", "A1")
                col_idx, _ = _split_cell_ref(ref)
                if col_idx > max_col:
                    max_col = col_idx
                c_type = c_el.attrib.get("t", "")
                if c_type == "s":
                    v_el = c_el.find("main:v", NS)
                    val = shared[int(v_el.text)] if (v_el is not None and v_el.text is not None) else ""
                elif c_type == "inlineStr":
                    val = "".join(t.text or "" for t in c_el.findall(".//main:t", NS))
                elif c_type == "b":
                    v_el = c_el.find("main:v", NS)
                    val = "TRUE" if (v_el is not None and v_el.text == "1") else "FALSE"
                else:
                    v_el = c_el.find("main:v", NS)
                    val = v_el.text if (v_el is not None and v_el.text is not None) else ""
                cells[col_idx] = str(val).strip()
            rows_map[row_num] = cells

        width = max(max_col + 1, 17)
        rows = []
        for rnum in sorted(rows_map):
            cmap = rows_map[rnum]
            row = [cmap.get(i, "") for i in range(width)]
            if any(cell != "" for cell in row):
                rows.append(row)
        return rows


def _run_gsheets(args, account=None):
    env = os.environ.copy()
    if account:
        env["AGY_ACCOUNT"] = account
    res = subprocess.run(["gsheets"] + args, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"gsheets {' '.join(args)} failed (exit {res.returncode}):\n{res.stderr or res.stdout}")
    return res.stdout


def read_gsheets_rows(spreadsheet_id, sheet_range="Pipeline!A1:Q1000", account=None):
    out = _run_gsheets(["readonly", "read", spreadsheet_id, sheet_range, "--json"], account=account)
    payload = json.loads(out)
    if isinstance(payload, list):
        return [[str(c).strip() if c is not None else "" for c in row] for row in payload]
    if isinstance(payload, dict):
        values = payload.get("values") or payload.get("rows") or []
        return [[str(c).strip() if c is not None else "" for c in row] for row in values]
    return []


def _norm_header(name):
    return HEADER_ALIASES.get(name.strip(), name.strip())


def _pad_row(row, width=17):
    out = list(row[:width])
    while len(out) < width:
        out.append("")
    return out


def index_rows_by_key(rows):
    if not rows:
        return [], {}
    headers = [_norm_header(h) for h in _pad_row(rows[0])]
    records = {}
    for row_idx, raw in enumerate(rows[1:], start=2):
        padded = _pad_row(raw, len(headers))
        key = padded[0].strip()
        if not key:
            continue
        records[key] = {"row_num": row_idx, "values": padded}
    return headers, records


def compute_diff(local_rows, remote_rows):
    l_headers, l_map = index_rows_by_key(local_rows)
    r_headers, r_map = index_rows_by_key(remote_rows)

    local_only = [k for k in l_map if k not in r_map]
    remote_only = [k for k in r_map if k not in l_map]
    changed = []
    for k in l_map:
        if k not in r_map:
            continue
        diffs = []
        for idx, (raw_l, raw_r) in enumerate(zip(l_map[k]["values"], r_map[k]["values"])):
            col_name = l_headers[idx] if idx < len(l_headers) else f"Col{idx+1}"
            if _norm_val(raw_l, col_name) != _norm_val(raw_r, col_name):
                diffs.append({"col": col_name, "local": raw_l, "remote": raw_r})
        if diffs:
            changed.append({"job_key": k, "remote_row": r_map[k]["row_num"], "diffs": diffs})

    return {
        "local_rows": len(l_map),
        "remote_rows": len(r_map),
        "headers_match": l_headers[:17] == r_headers[:17],
        "local_only": local_only,
        "remote_only": remote_only,
        "changed_count": len(changed),
        "changed": changed[:25],
    }


def _escape_gsheets_cell(val):
    return str(val).replace("|", "/").replace(",", " ").replace("\n", " ")


def push_to_gsheets(spreadsheet_id, local_rows, remote_rows, account=None, dry_run=False):
    _, l_map = index_rows_by_key(local_rows)
    _, r_map = index_rows_by_key(remote_rows)
    diff = compute_diff(local_rows, remote_rows)

    actions = []
    for k in diff["local_only"]:
        vals = _pad_row(l_map[k]["values"], 17)
        actions.append({"action": "append", "job_key": k})
        if not dry_run:
            row_str = ",".join(_escape_gsheets_cell(v) for v in vals)
            _run_gsheets(["mutate", "append", spreadsheet_id, "Pipeline!A:Q", row_str], account=account)

    for item in diff["changed"]:
        k = item["job_key"]
        rnum = item["remote_row"]
        vals = _pad_row(l_map[k]["values"], 17)
        actions.append({"action": "update", "job_key": k, "range": f"Pipeline!A{rnum}:Q{rnum}", "fields": [d["col"] for d in item["diffs"]]})
        if not dry_run:
            row_str = ",".join(_escape_gsheets_cell(v) for v in vals)
            _run_gsheets(["mutate", "write", spreadsheet_id, f"Pipeline!A{rnum}:Q{rnum}", row_str], account=account)

    return {"dry_run": dry_run, "actions_count": len(actions), "actions": actions}


def pull_from_gsheets(spreadsheet_id, local_xlsx_path, account=None, dry_run=False):
    if dry_run:
        return {"dry_run": True, "would_export": spreadsheet_id, "to": local_xlsx_path}
    os.makedirs(os.path.dirname(os.path.abspath(local_xlsx_path)), exist_ok=True)
    _run_gsheets(["readonly", "export", spreadsheet_id, local_xlsx_path, "--format", "xlsx"], account=account)
    return {"dry_run": False, "exported": spreadsheet_id, "to": local_xlsx_path}


def load_config(config_path):
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    ws_root = cfg.get("workspace_root") or os.path.dirname(os.path.abspath(config_path))
    return cfg, ws_root


def parse_args():
    parser = argparse.ArgumentParser(description="Dual-sync local Pipeline .xlsx with Google Sheets.")
    parser.add_argument("--config", required=True, help="Path to job_os.config.json")
    parser.add_argument("--direction", choices=["status", "pull", "push", "sync"], default="status")
    parser.add_argument("--account", default=None, help="Override AGY_ACCOUNT for gsheets CLI")
    parser.add_argument("--dry-run", action="store_true", help="Report actions without mutating files or sheets")
    return parser.parse_args()


def main():
    args = parse_args()
    cfg, ws_root = load_config(args.config)
    p_cfg = ((cfg.get("cloud") or {}).get("pipeline")) or {}
    spreadsheet_id = p_cfg.get("spreadsheet_id")
    if not spreadsheet_id:
        raise ValueError("cloud.pipeline.spreadsheet_id is not set in job_os.config.json")
    local_rel = p_cfg.get("local_xlsx_path") or "00_Master_Job_Pipeline.xlsx"
    local_xlsx = local_rel if os.path.isabs(local_rel) else os.path.join(ws_root, local_rel)
    account = args.account or p_cfg.get("gsheets_account_label")

    local_rows = read_xlsx_sheet(local_xlsx, "Pipeline") if os.path.isfile(local_xlsx) else []
    remote_rows = read_gsheets_rows(spreadsheet_id, "Pipeline!A1:Q1000", account=account)

    if args.direction == "status":
        print(json.dumps(compute_diff(local_rows, remote_rows), indent=2))
    elif args.direction == "pull":
        result = {"diff_before": compute_diff(local_rows, remote_rows), "pull": pull_from_gsheets(spreadsheet_id, local_xlsx, account=account, dry_run=args.dry_run)}
        print(json.dumps(result, indent=2))
    elif args.direction == "push":
        print(json.dumps(push_to_gsheets(spreadsheet_id, local_rows, remote_rows, account=account, dry_run=args.dry_run), indent=2))
    elif args.direction == "sync":
        push_res = push_to_gsheets(spreadsheet_id, local_rows, remote_rows, account=account, dry_run=args.dry_run)
        pull_res = pull_from_gsheets(spreadsheet_id, local_xlsx, account=account, dry_run=args.dry_run)
        print(json.dumps({"push": push_res, "pull": pull_res}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
