#!/usr/bin/env python3
"""
Data-driven 1-page resume renderer.
Builds <prefix>.docx (standards-compliant OOXML) and <prefix>.pdf via Chrome headless
from a JSON master profile plus an optional JSON override.
Defaults to a single-column ATS layout (zero <w:tbl> layout tables in DOCX),
runs a built-in strict voice audit, falls back to always-local profiles when
cloud-synced FileProvider stubs are dataless/missing, auto-retries compact CSS if a PDF
overflows 1 page, and verifies 1 page + >= 500 extracted chars via pypdf.
"""

import argparse
import copy
import html
import json
import os
import re
import subprocess
import sys
import zipfile
from xml.sax.saxutils import escape

WORKSPACE = os.environ.get("JOB_TOOLKIT_WORKSPACE", os.getcwd())
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_PROFILES_DIR = os.path.join(SKILL_DIR, "profiles")
DEFAULT_PROFILE = "examples/candidate_profile.example.json"
DEFAULT_OUT_PREFIX = "out/Candidate_Resume"
SCRATCH_DIR = "/tmp/build_resume_scratch"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME_PROFILE_DIR = "/tmp/chrome_pdf_profile"
PYPDF_FALLBACK_PYTHON = os.environ.get("PYPDF_PYTHON", "python3")

SF_DATALESS = 0x40000000
LOCAL_FALLBACK_MAP = {}

# Colors (canonical Dec 28 palette)
C_TEXT = "111827"
C_DARK = "1F2937"
C_TEAL = "0F4C5C"
C_MUTED = "4B5563"
C_RULE = "CBD5E1"

FONT = "Arial"

# Strict Voice Audit rules (synced with voice_profile.md)
BANNED_TERMS = [
    "resonates most",
    "high-stakes",
    "seamlessly",
    "landscape",
    "delve",
    "elevate",
    "spearheaded",
    "synergy",
    "synergies",
    "guarded inquiry",
    "smoothest closes",
    "thrive in fast-paced environments",
    "leveraging",
    "results-driven",
    "dynamic",
]

CONTRAST_PATTERNS = [
    (r"\bit wasn['\u2019]t just\b", "AI contrast template: 'it wasn't just'"),
    (r"\brather than\b", "AI contrast template: 'rather than'"),
    (r"\binstead of\b", "AI contrast template: 'instead of'"),
    (r"\bmore than just\b", "AI contrast template: 'more than just'"),
]

SKIP_AUDIT_KEYS = {"url", "link_url"}


# ---------------------------------------------------------------------------
# Voice Audit
# ---------------------------------------------------------------------------
def _iter_audit_strings(obj, path="$"):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in SKIP_AUDIT_KEYS:
                continue
            yield from _iter_audit_strings(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            yield from _iter_audit_strings(item, f"{path}[{idx}]")


def find_voice_violations(data):
    """Return a list of (json_path, rule_description, snippet) tuples."""
    violations = []
    for path, text in _iter_audit_strings(data):
        if "\u2014" in text or "&mdash;" in text:
            violations.append((path, "em-dash prohibited", text[:120]))
        if " \u2013 " in text or "&ndash;" in text:
            violations.append((path, "en-dash sentence break prohibited", text[:120]))
        low = text.lower()
        for term in BANNED_TERMS:
            if re.search(r"\b" + re.escape(term) + r"\b", low):
                violations.append((path, f"banned term '{term}'", text[:120]))
        for pat, desc in CONTRAST_PATTERNS:
            if re.search(pat, low):
                violations.append((path, desc, text[:120]))
    return violations


def audit_voice(data, allow_warnings=False):
    """Run strict voice audit on merged resume data."""
    violations = find_voice_violations(data)
    if not violations:
        print("Voice Audit: PASS")
        return

    print(f"Voice Audit: FAIL ({len(violations)} violation(s)):", file=sys.stderr)
    for path, rule, snippet in violations:
        print(f"  - {path}: {rule} | {snippet!r}", file=sys.stderr)

    if allow_warnings:
        print("Voice Audit: continuing due to --allow-voice-warnings", file=sys.stderr)
        return

    raise ValueError(f"Voice Audit failed with {len(violations)} violation(s). Fix copy or pass --allow-voice-warnings.")


# ---------------------------------------------------------------------------
# Profile Loading, Local Fallback & Deep Merge
# ---------------------------------------------------------------------------
def resolve_input_path(raw_path):
    """Resolve an input JSON path: absolute, CWD-relative if present, else WORKSPACE-relative."""
    if os.path.isabs(raw_path):
        return raw_path
    if os.path.exists(raw_path):
        return os.path.abspath(raw_path)
    return os.path.join(WORKSPACE, raw_path)


def _is_dataless(path):
    try:
        st = os.stat(path)
        return (getattr(st, "st_flags", 0) & SF_DATALESS) != 0
    except OSError:
        return True


def _resolve_local_fallback(profile_path):
    base = os.path.basename(profile_path)
    mapped = LOCAL_FALLBACK_MAP.get(base, base)
    candidates = [
        os.path.join(LOCAL_PROFILES_DIR, mapped),
        os.path.join(LOCAL_PROFILES_DIR, base),
    ]
    for cand in candidates:
        if os.path.isfile(cand) and not _is_dataless(cand):
            return cand
    return None


def _load_json_with_fallback(raw_path, allow_local_fallback=False):
    resolved = resolve_input_path(raw_path)
    if allow_local_fallback and (not os.path.isfile(resolved) or _is_dataless(resolved)):
        fallback = _resolve_local_fallback(resolved)
        if fallback:
            reason = "missing" if not os.path.isfile(resolved) else "dataless/evicted"
            print(f"[fallback] Workspace profile is {reason}; using local mirror: {fallback}")
            with open(fallback, "r", encoding="utf-8") as f:
                return json.load(f)

    try:
        with open(resolved, "r", encoding="utf-8") as f:
            return json.load(f)
    except OSError as exc:
        if allow_local_fallback:
            fallback = _resolve_local_fallback(resolved)
            if fallback:
                print(f"[fallback] Could not read {resolved} ({exc}); using local mirror: {fallback}")
                with open(fallback, "r", encoding="utf-8") as f:
                    return json.load(f)
        raise


def _find_list_patch_index(items, key):
    """Resolve a dict patch key against a list by integer index or item 'id'."""
    if isinstance(key, str) and key.isdigit():
        idx = int(key)
        if 0 <= idx < len(items):
            return idx
        raise IndexError(f"Override index {idx} out of range for list of length {len(items)}.")
    for idx, item in enumerate(items):
        if isinstance(item, dict) and item.get("id") == key:
            return idx
    raise KeyError(f"Override key {key!r} not found in list items.")


def deep_merge(base, override):
    """Deep-merge override onto base without mutating inputs.
    - dict + dict: recursive merge (override value None clears the key).
    - list + dict: patch items by stringified 0-based index ('0', '1', ...) or dict item 'id';
                   setting an entry to None deletes that list item.
    - all other combinations: override replaces base.
    """
    if isinstance(base, dict) and isinstance(override, dict):
        merged = copy.deepcopy(base)
        for key, val in override.items():
            if key in merged and merged[key] is not None and val is not None:
                merged[key] = deep_merge(merged[key], val)
            else:
                merged[key] = copy.deepcopy(val)
        return merged

    if isinstance(base, list) and isinstance(override, dict):
        merged = copy.deepcopy(base)
        indices_to_delete = set()
        for key, val in override.items():
            idx = _find_list_patch_index(merged, key)
            if val is None:
                indices_to_delete.add(idx)
            else:
                merged[idx] = deep_merge(merged[idx], val)
        if indices_to_delete:
            merged = [item for i, item in enumerate(merged) if i not in indices_to_delete]
        return merged

    return copy.deepcopy(override)


def load_resume_data(profile_path, override_path=None):
    """Load base profile JSON (with local fallback) and optionally deep-merge an override JSON."""
    data = _load_json_with_fallback(profile_path, allow_local_fallback=True)
    if override_path:
        override_data = _load_json_with_fallback(override_path, allow_local_fallback=False)
        data = deep_merge(data, override_data)
    return data


# ---------------------------------------------------------------------------
# Dual-Schema Normalizers
# ---------------------------------------------------------------------------
def normalize_contact_items(raw_items):
    """Normalize contact_items from [{label, url}] or [[label, url]] into (label, url) tuples."""
    items = []
    for entry in raw_items or []:
        if isinstance(entry, dict):
            items.append((entry["label"], entry.get("url")))
        else:
            items.append((entry[0], entry[1] if len(entry) > 1 else None))
    return items


def normalize_stack_items(raw_items):
    """Normalize [{label, values}] or [[label, values]] into (label, values) tuples."""
    items = []
    for entry in raw_items or []:
        if isinstance(entry, dict):
            items.append((entry["label"], entry["values"]))
        else:
            items.append((entry[0], entry[1]))
    return items


def normalize_skills_rows(data):
    """Return list of (label, values) supporting new 'skills' or legacy 'core_strengths'+'technical_stack'."""
    if data.get("skills"):
        return normalize_stack_items(data.get("skills"))
    rows = []
    strengths = data.get("core_strengths") or []
    if strengths:
        heading = data.get("core_strengths_heading", "Core Strengths")
        rows.append((heading, ", ".join(strengths)))
    stack = normalize_stack_items(data.get("technical_stack"))
    if stack:
        rows.extend(stack)
    return rows


def normalize_cert_items(raw_items):
    """Normalize certifications from strings, [{name, meta}], or [[name, meta]] into (name, meta)."""
    items = []
    for entry in raw_items or []:
        if isinstance(entry, str):
            items.append((entry, ""))
        elif isinstance(entry, dict):
            items.append((entry.get("name", ""), entry.get("meta", "")))
        else:
            items.append((entry[0], entry[1] if len(entry) > 1 else ""))
    return items


def normalize_earlier_roles(data):
    """Support either 'earlier_roles' (list) or 'earlier_role' (single dict)."""
    roles = []
    if data.get("earlier_roles"):
        roles.extend(data["earlier_roles"])
    elif data.get("earlier_role"):
        roles.append(data["earlier_role"])
    return roles


def normalize_projects(data):
    """Support new 'projects.items' list and legacy 'projects.text'."""
    projects = data.get("projects")
    if not projects:
        return None, []
    heading = projects.get("heading", "AI & Sales Automation Projects")
    if projects.get("items"):
        return heading, list(projects["items"])
    if projects.get("text"):
        item = {
            "title": "",
            "tech": "",
            "description": projects["text"],
            "link_text": projects.get("link_text"),
            "link_url": projects.get("link_url"),
        }
        return heading, [item]
    return None, []


# ---------------------------------------------------------------------------
# OOXML (.docx) Helpers
# ---------------------------------------------------------------------------
def rpr(size_pt, bold=False, italic=False, color=C_TEXT, font=FONT, underline=False):
    sz = int(round(size_pt * 2))
    parts = [
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>',
        f'<w:color w:val="{color}"/>',
        f'<w:sz w:val="{sz}"/>',
        f'<w:szCs w:val="{sz}"/>',
    ]
    if bold:
        parts.append("<w:b/>")
    if italic:
        parts.append("<w:i/>")
    if underline:
        parts.append('<w:u w:val="single"/>')
    return f"<w:rPr>{''.join(parts)}</w:rPr>"


def run(text, size_pt=9.0, bold=False, italic=False, color=C_TEXT, underline=False):
    return (
        f'<w:r>{rpr(size_pt, bold=bold, italic=italic, color=color, underline=underline)}'
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def hlink(rid, text, size_pt=8.6, bold=False, color=C_MUTED):
    return (
        f'<w:hyperlink r:id="{rid}">'
        f'<w:r>{rpr(size_pt, bold=bold, color=color)}'
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
        f'</w:hyperlink>'
    )


def para(
    runs_xml,
    space_before=0,
    space_after=0,
    line_twips=None,
    align=None,
    borders_xml="",
    indent_xml="",
    tabs_xml="",
    keep_next=False,
    keep_lines=False,
):
    ppr = []
    if keep_next:
        ppr.append("<w:keepNext/>")
    if keep_lines:
        ppr.append("<w:keepLines/>")
    if borders_xml:
        ppr.append(f"<w:pBdr>{borders_xml}</w:pBdr>")
    if tabs_xml:
        ppr.append(f"<w:tabs>{tabs_xml}</w:tabs>")
    sp_attrs = f'w:before="{int(round(space_before * 20))}" w:after="{int(round(space_after * 20))}"'
    if line_twips is not None:
        sp_attrs += f' w:line="{line_twips}" w:lineRule="exact"'
    ppr.append(f"<w:spacing {sp_attrs}/>")
    if indent_xml:
        ppr.append(indent_xml)
    if align:
        ppr.append(f'<w:jc w:val="{align}"/>')
    return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{runs_xml}</w:p>"


def section_heading_docx(title, space_before=8, size_pt=9.0, space_after=4.0):
    bdr = f'<w:bottom w:val="single" w:sz="6" w:space="2" w:color="{C_RULE}"/>'
    return para(
        run(title.upper(), size_pt=size_pt, bold=True, color=C_TEAL),
        space_before=space_before,
        space_after=space_after,
        line_twips=216,
        borders_xml=bdr,
        keep_next=True,
    )


def bullet_para_docx(text_runs_xml, space_after=2.4, size_pt=8.75, line_twips=226):
    indent = '<w:ind w:left="190" w:hanging="130"/>'
    runs = (
        run("\u2022", size_pt=size_pt, bold=True, color=C_TEAL)
        + "<w:r><w:tab/></w:r>"
        + text_runs_xml
    )
    tabs = '<w:tab w:val="left" w:pos="190"/>'
    return para(
        runs,
        space_before=0,
        space_after=space_after,
        line_twips=line_twips,
        indent_xml=indent,
        tabs_xml=tabs,
        keep_lines=True,
    )


def _write_docx_zip(out_docx, body_xml, sect_pr, rels):
    document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <w:body>
    {body_xml}
    {sect_pr}
  </w:body>
</w:document>
"""

    styles_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault>
      <w:rPr>
        <w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>
        <w:color w:val="{C_DARK}"/>
        <w:sz w:val="18"/>
        <w:szCs w:val="18"/>
      </w:rPr>
    </w:rPrDefault>
    <w:pPrDefault>
      <w:pPr>
        <w:spacing w:after="0" w:before="0" w:line="228" w:lineRule="auto"/>
      </w:pPr>
    </w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:qFormat/>
  </w:style>
</w:styles>
"""

    content_types_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>
"""

    root_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>
"""

    rel_entries = []
    for rid, rtype, target, mode in rels:
        m = f' TargetMode="{mode}"' if mode else ""
        rel_entries.append(f'  <Relationship Id="{rid}" Type="{rtype}" Target="{escape(target)}"{m}/>')
    doc_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        + "\n".join(rel_entries)
        + "\n</Relationships>\n"
    )

    os.makedirs(os.path.dirname(os.path.abspath(out_docx)), exist_ok=True)
    with zipfile.ZipFile(out_docx, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/styles.xml", styles_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels_xml)


def build_docx_single(data, out_docx):
    """Single-column linear ATS OOXML .docx with ZERO <w:tbl> layout tables."""
    name = data["name"]
    headline = data["headline"]
    contact_items = normalize_contact_items(data.get("contact_items"))
    summary = data.get("summary", "")
    experience_heading = data.get("experience_heading", "Professional Experience")
    experience = data.get("experience", [])
    earlier_roles = normalize_earlier_roles(data)
    proj_heading, proj_items = normalize_projects(data)
    skills_heading = data.get("skills_heading", "Skills")
    skills_rows = normalize_skills_rows(data)
    availability = data.get("availability")
    certifications_heading = data.get("certifications_heading", "Certifications")
    certifications = normalize_cert_items(data.get("certifications"))
    education_heading = data.get("education_heading", "Education")
    education = data.get("education")

    rels = [
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles", "styles.xml", None),
    ]
    url_to_rid = {}

    def get_link_rid(url):
        if url not in url_to_rid:
            rid = f"rId{len(rels) + 1}"
            url_to_rid[url] = rid
            rels.append(
                (
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                    url,
                    "External",
                )
            )
        return url_to_rid[url]

    # US Letter 8.5 x 11 in -> 12240 x 15840 twips
    # Margins: top/bottom 0.36 in (518 twips), left/right 0.48 in (691 twips)
    # Usable width = 12240 - 1382 = 10858 twips
    CONTENT_W = 10858
    tab_right = f'<w:tab w:val="right" w:pos="{CONTENT_W}"/>'

    body_parts = []

    # 1. Name
    body_parts.append(
        para(
            run(name, size_pt=19.5, bold=True, color=C_TEXT),
            space_before=0,
            space_after=1.5,
            line_twips=420,
            keep_next=True,
        )
    )

    # 2. Headline
    body_parts.append(
        para(
            run(headline, size_pt=9.9, bold=True, color=C_TEAL),
            space_before=0,
            space_after=2.0,
            line_twips=238,
            keep_next=True,
        )
    )

    # 3. Contact bar with bottom teal border
    contact_runs = []
    for idx, (label, url) in enumerate(contact_items):
        if idx > 0:
            contact_runs.append(run("  \u00b7  ", size_pt=8.6, color=C_MUTED))
        if url:
            contact_runs.append(hlink(get_link_rid(url), label, size_pt=8.6, color=C_MUTED))
        else:
            contact_runs.append(run(label, size_pt=8.6, color=C_MUTED))

    header_bdr = f'<w:bottom w:val="single" w:sz="14" w:space="4" w:color="{C_TEAL}"/>'
    body_parts.append(
        para(
            "".join(contact_runs),
            space_before=0,
            space_after=8.0,
            line_twips=212,
            borders_xml=header_bdr,
            keep_next=True,
        )
    )

    # 4. Summary with left teal accent bar
    if summary:
        summary_bdr = f'<w:left w:val="single" w:sz="20" w:space="8" w:color="{C_TEAL}"/>'
        body_parts.append(
            para(
                run(summary, size_pt=8.85, color=C_DARK),
                space_before=1.5,
                space_after=8.5,
                line_twips=232,
                borders_xml=summary_bdr,
                indent_xml='<w:ind w:left="125"/>',
                keep_lines=True,
            )
        )

    # 5. Professional Experience
    body_parts.append(section_heading_docx(experience_heading, space_before=0, size_pt=9.0, space_after=4.5))
    for i, role in enumerate(experience):
        sb = 0 if i == 0 else 6.0
        title_runs = (
            run(role["title"], size_pt=9.35, bold=True, color=C_TEXT)
            + "<w:r><w:tab/></w:r>"
            + run(role["dates"], size_pt=8.55, bold=True, color=C_TEAL)
        )
        body_parts.append(
            para(
                title_runs,
                space_before=sb,
                space_after=0.8,
                line_twips=226,
                tabs_xml=tab_right,
                keep_next=True,
            )
        )
        body_parts.append(
            para(
                run(role["company"], size_pt=8.65, bold=True, color=C_MUTED),
                space_before=0,
                space_after=2.0,
                line_twips=208,
                keep_next=True,
            )
        )
        bullets = role.get("bullets", [])
        for j, b in enumerate(bullets):
            sa = 2.2 if j < len(bullets) - 1 else 2.5
            body_parts.append(bullet_para_docx(run(b, size_pt=8.75, color=C_DARK), space_after=sa, size_pt=8.75, line_twips=226))

    # Earlier roles (compact single line)
    for idx, er in enumerate(earlier_roles):
        er_runs = (
            run(f"{er['role']}, ", size_pt=8.55, bold=True, color=C_TEXT)
            + run(er["company"], size_pt=8.55, color=C_DARK)
            + run(f" ({er['meta']}): ", size_pt=8.55, color=C_DARK)
            + run(er["summary"], size_pt=8.55, color=C_DARK)
        )
        body_parts.append(
            para(
                er_runs,
                space_before=5.0 if idx == 0 else 2.5,
                space_after=1.5 if idx < len(earlier_roles) - 1 else 4.0,
                line_twips=220,
                keep_lines=True,
            )
        )

    # 6. AI & Sales Automation Projects
    if proj_heading and proj_items:
        body_parts.append(section_heading_docx(proj_heading, space_before=6.0, size_pt=9.0, space_after=4.0))
        for idx, item in enumerate(proj_items):
            p_runs = []
            if item.get("title"):
                p_runs.append(run(item["title"], size_pt=8.7, bold=True, color=C_TEXT))
                if item.get("tech"):
                    p_runs.append(run(f" ({item['tech']}): ", size_pt=8.7, color=C_MUTED))
                else:
                    p_runs.append(run(": ", size_pt=8.7, bold=True, color=C_TEXT))
            desc = item.get("description", "")
            if item.get("link_url") and item.get("link_text"):
                desc_clean = desc.rstrip(".")
                p_runs.append(run(desc_clean + " (", size_pt=8.7, color=C_DARK))
                p_runs.append(hlink(get_link_rid(item["link_url"]), item["link_text"], size_pt=8.7, color=C_DARK))
                p_runs.append(run(").", size_pt=8.7, color=C_DARK))
            else:
                p_runs.append(run(desc, size_pt=8.7, color=C_DARK))
            sa = 2.4 if idx < len(proj_items) - 1 else 4.0
            body_parts.append(bullet_para_docx("".join(p_runs), space_after=sa, size_pt=8.7, line_twips=224))

    # 7. Skills
    if skills_rows:
        body_parts.append(section_heading_docx(skills_heading, space_before=6.0, size_pt=9.0, space_after=3.5))
        for idx, (label, vals) in enumerate(skills_rows):
            sa = 2.4 if idx < len(skills_rows) - 1 else 4.0
            body_parts.append(
                para(
                    run(f"{label}: ", size_pt=8.65, bold=True, color=C_TEXT)
                    + run(vals, size_pt=8.65, color=C_DARK),
                    space_before=0,
                    space_after=sa,
                    line_twips=224,
                    keep_lines=True,
                )
            )

    # Optional Availability (legacy override support)
    if availability and (availability.get("headline") or availability.get("detail")):
        avail_heading = availability.get("heading", "Availability")
        body_parts.append(section_heading_docx(avail_heading, space_before=6.0, size_pt=9.0, space_after=3.5))
        parts = [x for x in (availability.get("headline"), availability.get("detail")) if x]
        body_parts.append(
            para(
                run(" | ".join(parts), size_pt=8.65, color=C_DARK),
                space_before=0,
                space_after=4.0,
                line_twips=222,
                keep_lines=True,
            )
        )

    # 8. Certifications (single-line)
    if certifications:
        body_parts.append(section_heading_docx(certifications_heading, space_before=6.0, size_pt=9.0, space_after=3.5))
        cert_strs = [f"{cname} ({cmeta})" if cmeta else cname for cname, cmeta in certifications]
        body_parts.append(
            para(
                run(" \u00b7 ".join(cert_strs), size_pt=8.65, color=C_DARK),
                space_before=0,
                space_after=4.0,
                line_twips=222,
                keep_lines=True,
            )
        )

    # 9. Education (single-line)
    if education:
        body_parts.append(section_heading_docx(education_heading, space_before=6.0, size_pt=9.0, space_after=3.5))
        edu_runs = run(education["school"], size_pt=8.65, bold=True, color=C_TEXT)
        rest_parts = [x for x in (education.get("program"), education.get("meta")) if x]
        if rest_parts:
            if len(rest_parts) == 2:
                edu_runs += run(f" | {rest_parts[0]} ({rest_parts[1]})", size_pt=8.65, color=C_DARK)
            else:
                edu_runs += run(f" | {rest_parts[0]}", size_pt=8.65, color=C_DARK)
        body_parts.append(
            para(
                edu_runs,
                space_before=0,
                space_after=0,
                line_twips=222,
                keep_lines=True,
            )
        )

    sect_pr = """
    <w:sectPr>
      <w:pgSz w:w="12240" w:h="15840"/>
      <w:pgMar w:top="518" w:right="691" w:bottom="518" w:left="691" w:header="360" w:footer="360" w:gutter="0"/>
    </w:sectPr>
    """
    _write_docx_zip(out_docx, "".join(body_parts), sect_pr, rels)
    print("Wrote DOCX (single-column, 0 tables):", out_docx)


def build_docx_two_column(data, out_docx):
    """Legacy two-column OOXML .docx retained for backwards compatibility."""
    name = data["name"]
    headline = data["headline"]
    contact_items = normalize_contact_items(data.get("contact_items"))
    summary = data.get("summary", "")
    experience_heading = data.get("experience_heading", "Professional Experience")
    experience = data.get("experience", [])
    earlier_roles = normalize_earlier_roles(data)
    proj_heading, proj_items = normalize_projects(data)
    technical_stack_heading = data.get("technical_stack_heading", "Technical Stack")
    technical_stack = normalize_stack_items(data.get("technical_stack")) or normalize_stack_items(data.get("skills"))
    core_strengths_heading = data.get("core_strengths_heading", "Core Strengths")
    core_strengths = data.get("core_strengths") or []
    core_strengths_style = data.get("core_strengths_style", "inline")
    availability = data.get("availability")
    certifications_heading = data.get("certifications_heading", "Certifications")
    certifications = normalize_cert_items(data.get("certifications"))
    education_heading = data.get("education_heading", "Education")
    education = data.get("education")

    rels = [
        ("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles", "styles.xml", None),
    ]
    url_to_rid = {}

    def get_link_rid(url):
        if url not in url_to_rid:
            rid = f"rId{len(rels) + 1}"
            url_to_rid[url] = rid
            rels.append(
                (
                    rid,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                    url,
                    "External",
                )
            )
        return url_to_rid[url]

    LEFT_W = 7200
    RIGHT_W = 3600
    LEFT_TEXT_W = 6960
    body_parts = []

    body_parts.append(para(run(name, size_pt=21.0, bold=True, color=C_TEXT), space_after=2, line_twips=460, keep_next=True))
    body_parts.append(para(run(headline, size_pt=10.5, bold=True, color=C_TEAL), space_after=3.5, line_twips=260, keep_next=True))

    contact_runs = []
    for idx, (label, url) in enumerate(contact_items):
        if idx > 0:
            contact_runs.append(run("  \u00b7  ", size_pt=9.0, color=C_MUTED))
        if url:
            contact_runs.append(hlink(get_link_rid(url), label, size_pt=9.0, color=C_MUTED))
        else:
            contact_runs.append(run(label, size_pt=9.0, color=C_MUTED))
    header_bdr = f'<w:bottom w:val="single" w:sz="14" w:space="5" w:color="{C_TEAL}"/>'
    body_parts.append(para("".join(contact_runs), space_after=8, line_twips=230, borders_xml=header_bdr, keep_next=True))

    if summary:
        summary_bdr = f'<w:left w:val="single" w:sz="16" w:space="8" w:color="{C_TEAL}"/>'
        body_parts.append(
            para(run(summary, size_pt=9.2, color=C_DARK), space_before=2, space_after=9, line_twips=248, borders_xml=summary_bdr, indent_xml='<w:ind w:left="115"/>', keep_lines=True)
        )

    left_xml = [section_heading_docx(experience_heading, space_before=0, size_pt=9.3, space_after=4.5)]
    tab_right = f'<w:tab w:val="right" w:pos="{LEFT_TEXT_W}"/>'
    for i, role in enumerate(experience):
        sb = 0 if i == 0 else 7.0
        title_runs = run(role["title"], size_pt=9.9, bold=True, color=C_TEXT) + "<w:r><w:tab/></w:r>" + run(role["dates"], size_pt=8.9, bold=True, color=C_TEAL)
        left_xml.append(para(title_runs, space_before=sb, space_after=1.5, line_twips=248, tabs_xml=tab_right, keep_next=True))
        left_xml.append(para(run(role["company"], size_pt=9.1, bold=True, color=C_MUTED), space_after=3.0, line_twips=225, keep_next=True))
        for j, b in enumerate(role.get("bullets", [])):
            sa = 3.0 if j < len(role["bullets"]) - 1 else 3.5
            left_xml.append(bullet_para_docx(run(b, size_pt=9.1, color=C_DARK), space_after=sa, size_pt=9.1, line_twips=242))

    for idx, er in enumerate(earlier_roles):
        er_runs = (
            run(f"{er['role']}, ", size_pt=9.1, bold=True, color=C_TEXT)
            + run(er["company"], size_pt=9.1, bold=True, color=C_MUTED)
            + run(f" ({er['meta']}): ", size_pt=8.6, color=C_MUTED)
            + run(er["summary"], size_pt=8.9, color=C_DARK)
        )
        is_last = idx == len(earlier_roles) - 1
        left_xml.append(para(er_runs, space_before=6.5 if idx == 0 else 4.0, space_after=7 if (is_last and proj_items) else (2 if is_last else 3.5), line_twips=236, keep_lines=True))

    if proj_heading and proj_items:
        left_xml.append(section_heading_docx(proj_heading, space_before=5, size_pt=9.3, space_after=4.0))
        for item in proj_items:
            p_runs = []
            if item.get("title"):
                p_runs.append(run(item["title"] + (f" ({item['tech']}): " if item.get("tech") else ": "), size_pt=9.0, bold=True, color=C_TEXT))
            desc = item.get("description", "")
            if item.get("link_url") and item.get("link_text"):
                p_runs.append(run(desc.rstrip(".") + " | ", size_pt=9.0, color=C_DARK))
                p_runs.append(hlink(get_link_rid(item["link_url"]), item["link_text"], size_pt=9.0, bold=True, color=C_TEAL))
                p_runs.append(run(".", size_pt=9.0, color=C_DARK))
            else:
                p_runs.append(run(desc, size_pt=9.0, color=C_DARK))
            left_xml.append(para("".join(p_runs), space_before=1, space_after=2.5, line_twips=238, keep_lines=True))

    right_xml = []

    def sidebar_sb():
        return 0 if not right_xml else 5

    if technical_stack:
        right_xml.append(section_heading_docx(technical_stack_heading, space_before=sidebar_sb(), size_pt=9.3, space_after=4.0))
        for idx, (label, vals) in enumerate(technical_stack):
            sa = 5.5 if idx < len(technical_stack) - 1 else 7.0
            right_xml.append(para(run(label + ": ", size_pt=9.0, bold=True, color=C_TEXT) + run(vals, size_pt=8.9, color=C_DARK), space_before=1 if idx == 0 else 0, space_after=sa, line_twips=236, keep_lines=True))

    if core_strengths:
        right_xml.append(section_heading_docx(core_strengths_heading, space_before=sidebar_sb(), size_pt=9.3, space_after=4.0))
        if core_strengths_style == "bullets":
            for idx, item in enumerate(core_strengths):
                sa = 3.0 if idx < len(core_strengths) - 1 else 7.0
                right_xml.append(bullet_para_docx(run(item, size_pt=8.9, color=C_DARK), space_after=sa, size_pt=8.9, line_twips=232))
        else:
            right_xml.append(para(run(" \u00b7 ".join(core_strengths), size_pt=8.9, color=C_DARK), space_before=1, space_after=7, line_twips=240, keep_lines=True))

    if availability:
        right_xml.append(section_heading_docx(availability.get("heading", "Availability"), space_before=sidebar_sb(), size_pt=9.3, space_after=4.0))
        if availability.get("headline"):
            right_xml.append(para(run(availability["headline"], size_pt=8.9, bold=True, color=C_TEXT), space_before=1, space_after=2.0 if availability.get("detail") else 7, line_twips=226, keep_next=bool(availability.get("detail"))))
        if availability.get("detail"):
            right_xml.append(para(run(availability["detail"], size_pt=8.7, color=C_DARK), space_after=7, line_twips=224, keep_lines=True))

    if certifications:
        right_xml.append(section_heading_docx(certifications_heading, space_before=sidebar_sb(), size_pt=9.3, space_after=4.0))
        for idx, (cname, cmeta) in enumerate(certifications):
            right_xml.append(para(run(cname, size_pt=8.9, bold=True, color=C_TEXT), space_before=1 if idx == 0 else 4.5, space_after=0.5 if cmeta else 3.0, line_twips=226, keep_next=bool(cmeta)))
            if cmeta:
                right_xml.append(para(run(cmeta, size_pt=8.4, color=C_MUTED), space_after=3.0 if idx < len(certifications) - 1 else 7, line_twips=218, keep_lines=True))

    if education:
        right_xml.append(section_heading_docx(education_heading, space_before=sidebar_sb(), size_pt=9.3, space_after=4.0))
        right_xml.append(para(run(education["school"], size_pt=9.2, bold=True, color=C_TEXT), space_before=1, space_after=1.5, line_twips=230, keep_next=True))
        if education.get("program"):
            right_xml.append(para(run(education["program"], size_pt=8.8, color=C_DARK), space_after=1.5, line_twips=222, keep_next=True))
        if education.get("meta"):
            right_xml.append(para(run(education["meta"], size_pt=8.4, color=C_MUTED), space_after=0, line_twips=216, keep_lines=True))

    table_xml = f"""
    <w:tbl>
      <w:tblPr>
        <w:tblW w:w="{LEFT_W + RIGHT_W}" w:type="dxa"/>
        <w:tblLayout w:type="fixed"/>
        <w:tblBorders>
          <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>
          <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>
          <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>
          <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>
          <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>
          <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>
        </w:tblBorders>
        <w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar>
      </w:tblPr>
      <w:tblGrid><w:gridCol w:w="{LEFT_W}"/><w:gridCol w:w="{RIGHT_W}"/></w:tblGrid>
      <w:tr>
        <w:trPr><w:cantSplit/></w:trPr>
        <w:tc><w:tcPr><w:tcW w:w="{LEFT_W}" w:type="dxa"/><w:tcMar><w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:left w:w="0" w:type="dxa"/><w:right w:w="240" w:type="dxa"/></w:tcMar><w:vAlign w:val="top"/></w:tcPr>{''.join(left_xml)}</w:tc>
        <w:tc><w:tcPr><w:tcW w:w="{RIGHT_W}" w:type="dxa"/><w:tcMar><w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:left w:w="210" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tcMar><w:vAlign w:val="top"/></w:tcPr>{''.join(right_xml)}</w:tc>
      </w:tr>
    </w:tbl>
    """
    body_parts.append(table_xml)

    sect_pr = """
    <w:sectPr>
      <w:pgSz w:w="12240" w:h="15840"/>
      <w:pgMar w:top="648" w:right="720" w:bottom="605" w:left="720" w:header="360" w:footer="360" w:gutter="0"/>
    </w:sectPr>
    """
    _write_docx_zip(out_docx, "".join(body_parts), sect_pr, rels)
    print("Wrote DOCX (two-column):", out_docx)


# ---------------------------------------------------------------------------
# HTML Renderers (Single-Column Default + Legacy Two-Column)
# ---------------------------------------------------------------------------
def build_html_single(data, out_html, compact=False):
    name = data["name"]
    headline = data["headline"]
    doc_title = data.get("document_title", f"{name} | Resume")
    contact_items = normalize_contact_items(data.get("contact_items"))
    summary = data.get("summary", "")
    experience_heading = data.get("experience_heading", "Professional Experience")
    experience = data.get("experience", [])
    earlier_roles = normalize_earlier_roles(data)
    proj_heading, proj_items = normalize_projects(data)
    skills_heading = data.get("skills_heading", "Skills")
    skills_rows = normalize_skills_rows(data)
    availability = data.get("availability")
    certifications_heading = data.get("certifications_heading", "Certifications")
    certifications = normalize_cert_items(data.get("certifications"))
    education_heading = data.get("education_heading", "Education")
    education = data.get("education")

    page_margin = "0.30in 0.44in 0.30in 0.44in" if compact else "0.36in 0.48in 0.36in 0.48in"
    body_fs = "8.4pt" if compact else "8.85pt"
    body_lh = "1.25" if compact else "1.32"
    sec_mb = "6pt" if compact else "8.5pt"
    role_mb = "5pt" if compact else "7pt"
    li_fs = "8.3pt" if compact else "8.75pt"
    li_lh = "1.24" if compact else "1.31"
    li_mb = "1.6pt" if compact else "2.2pt"
    header_mb = "6pt" if compact else "8.5pt"
    summary_mb = "6.5pt" if compact else "9.5pt"

    contact_html = []
    for label, url in contact_items:
        if url:
            contact_html.append(f'<a href="{html.escape(url)}">{html.escape(label)}</a>')
        else:
            contact_html.append(html.escape(label))
    contact_bar = '<span class="sep">&middot;</span>'.join(contact_html)

    exp_blocks = []
    for role in experience:
        bullets_html = "".join(f"<li>{html.escape(b)}</li>" for b in role.get("bullets", []))
        exp_blocks.append(f"""
    <div class="role">
      <div class="role-header">
        <span class="role-title">{html.escape(role['title'])}</span>
        <span class="role-dates">{html.escape(role['dates'])}</span>
      </div>
      <div class="role-company">{html.escape(role['company'])}</div>
      <ul>{bullets_html}</ul>
    </div>""")

    earlier_html = "".join(
        f"""
    <p class="earlier-line"><strong>{html.escape(er['role'])}</strong>, {html.escape(er['company'])} ({html.escape(er['meta'])}): {html.escape(er['summary'])}</p>"""
        for er in earlier_roles
    )

    projects_section = ""
    if proj_heading and proj_items:
        item_lis = []
        for item in proj_items:
            parts = []
            if item.get("title"):
                parts.append(f"<strong>{html.escape(item['title'])}</strong>")
                if item.get("tech"):
                    parts.append(f' <span class="tech-tag">({html.escape(item["tech"])}):</span> ')
                else:
                    parts.append(": ")
            desc = item.get("description", "")
            if item.get("link_url") and item.get("link_text"):
                parts.append(
                    f'{html.escape(desc.rstrip("."))} '
                    f'(<a href="{html.escape(item["link_url"])}">{html.escape(item["link_text"])}</a>).'
                )
            else:
                parts.append(html.escape(desc))
            item_lis.append(f"<li>{''.join(parts)}</li>")
        projects_section = f"""
  <section>
    <h2>{html.escape(proj_heading)}</h2>
    <ul class="projects-list">
      {''.join(item_lis)}
    </ul>
  </section>"""

    skills_section = ""
    if skills_rows:
        rows_html = "\n    ".join(
            f'<div class="row-item"><strong>{html.escape(lbl)}:</strong> {html.escape(vals)}</div>'
            for lbl, vals in skills_rows
        )
        skills_section = f"""
  <section>
    <h2>{html.escape(skills_heading)}</h2>
    {rows_html}
  </section>"""

    avail_section = ""
    if availability and (availability.get("headline") or availability.get("detail")):
        avail_parts = [x for x in (availability.get("headline"), availability.get("detail")) if x]
        avail_section = f"""
  <section>
    <h2>{html.escape(availability.get('heading', 'Availability'))}</h2>
    <div class="row-item">{html.escape(' | '.join(avail_parts))}</div>
  </section>"""

    certs_section = ""
    if certifications:
        cert_line = " &middot; ".join(
            html.escape(f"{n} ({m})" if m else n) for n, m in certifications
        )
        certs_section = f"""
  <section>
    <h2>{html.escape(certifications_heading)}</h2>
    <div class="row-item">{cert_line}</div>
  </section>"""

    edu_section = ""
    if education:
        rest_parts = [x for x in (education.get("program"), education.get("meta")) if x]
        if len(rest_parts) == 2:
            rest = f" | {html.escape(rest_parts[0])} ({html.escape(rest_parts[1])})"
        elif rest_parts:
            rest = f" | {html.escape(rest_parts[0])}"
        else:
            rest = ""
        edu_section = f"""
  <section>
    <h2>{html.escape(education_heading)}</h2>
    <div class="row-item"><strong>{html.escape(education['school'])}</strong>{rest}</div>
  </section>"""

    summary_html = f'<div class="summary">{html.escape(summary)}</div>' if summary else ""

    doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(doc_title)}</title>
<style>
  @page {{
    size: letter;
    margin: {page_margin};
  }}
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}
  body {{
    font-family: Arial, "Helvetica Neue", Helvetica, sans-serif;
    color: #{C_DARK};
    font-size: {body_fs};
    line-height: {body_lh};
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  a {{
    color: inherit;
    text-decoration: none;
  }}
  header {{
    border-bottom: 1.75pt solid #{C_TEAL};
    padding-bottom: 4.5pt;
    margin-bottom: {header_mb};
  }}
  h1 {{
    font-size: 19.5pt;
    font-weight: 700;
    color: #{C_TEXT};
    line-height: 1.08;
    letter-spacing: -0.2pt;
    margin-bottom: 2pt;
  }}
  .headline {{
    font-size: 9.9pt;
    font-weight: 700;
    color: #{C_TEAL};
    margin-bottom: 2pt;
  }}
  .contact {{
    font-size: 8.6pt;
    color: #{C_MUTED};
  }}
  .sep {{
    margin: 0 4pt;
    color: #{C_MUTED};
  }}
  .summary {{
    border-left: 2.5pt solid #{C_TEAL};
    padding: 1.5pt 0 1.5pt 8.5pt;
    margin-bottom: {summary_mb};
    font-size: {body_fs};
    line-height: 1.35;
    color: #{C_DARK};
  }}
  h2 {{
    font-size: 9pt;
    font-weight: 700;
    color: #{C_TEAL};
    text-transform: uppercase;
    letter-spacing: 0.45pt;
    border-bottom: 0.85pt solid #{C_RULE};
    padding-bottom: 1.5pt;
    margin-bottom: 5pt;
  }}
  section {{
    margin-bottom: {sec_mb};
  }}
  section:last-of-type {{
    margin-bottom: 0;
  }}
  .role {{
    margin-bottom: {role_mb};
  }}
  .role:last-of-type {{
    margin-bottom: 5.5pt;
  }}
  .role-header {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10pt;
  }}
  .role-title {{
    font-size: 9.35pt;
    font-weight: 700;
    color: #{C_TEXT};
  }}
  .role-dates {{
    font-size: 8.55pt;
    font-weight: 700;
    color: #{C_TEAL};
    white-space: nowrap;
  }}
  .role-company {{
    font-size: 8.65pt;
    font-weight: 700;
    color: #{C_MUTED};
    margin-top: 0.5pt;
    margin-bottom: 2pt;
  }}
  ul {{
    list-style-type: disc;
    padding-left: 13pt;
    margin: 0;
  }}
  li {{
    font-size: {li_fs};
    line-height: {li_lh};
    margin-bottom: {li_mb};
    padding-left: 1pt;
  }}
  li:last-child {{
    margin-bottom: 0;
  }}
  li::marker {{
    color: #{C_TEAL};
  }}
  li strong {{
    color: #{C_TEXT};
  }}
  .earlier-line {{
    font-size: 8.55pt;
    line-height: 1.3;
    margin-top: 5.5pt;
    color: #{C_DARK};
  }}
  .earlier-line strong {{
    color: #{C_TEXT};
  }}
  .projects-list li {{
    font-size: {li_fs};
    line-height: {li_lh};
    margin-bottom: 2.6pt;
  }}
  .tech-tag {{
    color: #{C_MUTED};
    font-weight: 400;
  }}
  .row-item {{
    font-size: 8.65pt;
    line-height: 1.32;
    margin-bottom: 2.6pt;
  }}
  .row-item:last-child {{
    margin-bottom: 0;
  }}
  .row-item strong {{
    color: #{C_TEXT};
  }}
</style>
</head>
<body>
  <header>
    <h1>{html.escape(name)}</h1>
    <div class="headline">{html.escape(headline)}</div>
    <div class="contact">{contact_bar}</div>
  </header>

  {summary_html}

  <section>
    <h2>{html.escape(experience_heading)}</h2>
    {''.join(exp_blocks)}
    {earlier_html}
  </section>
  {projects_section}
  {skills_section}
  {avail_section}
  {certs_section}
  {edu_section}
</body>
</html>
"""
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(doc_html)
    print(f"Wrote HTML (single-column{', compact' if compact else ''}):", out_html)


def build_html_two_column(data, out_html, compact=False):
    name = data["name"]
    headline = data["headline"]
    doc_title = data.get("document_title", f"{name} | Resume")
    contact_items = normalize_contact_items(data.get("contact_items"))
    summary = data.get("summary", "")
    experience_heading = data.get("experience_heading", "Professional Experience")
    experience = data.get("experience", [])
    earlier_roles = normalize_earlier_roles(data)
    proj_heading, proj_items = normalize_projects(data)
    technical_stack_heading = data.get("technical_stack_heading", "Technical Stack")
    technical_stack = normalize_stack_items(data.get("technical_stack")) or normalize_stack_items(data.get("skills"))
    core_strengths_heading = data.get("core_strengths_heading", "Core Strengths")
    core_strengths = data.get("core_strengths") or []
    core_strengths_style = data.get("core_strengths_style", "inline")
    availability = data.get("availability")
    certifications_heading = data.get("certifications_heading", "Certifications")
    certifications = normalize_cert_items(data.get("certifications"))
    education_heading = data.get("education_heading", "Education")
    education = data.get("education")

    page_margin = "0.35in 0.42in 0.34in 0.42in" if compact else "0.45in 0.50in 0.42in 0.50in"
    body_fs = "8.6pt" if compact else "9.15pt"
    body_lh = "1.32" if compact else "1.40"

    contact_html = [
        f'<a href="{html.escape(url)}">{html.escape(label)}</a>' if url else f"<span>{html.escape(label)}</span>"
        for label, url in contact_items
    ]
    contact_bar = ' <span class="sep">&middot;</span> '.join(contact_html)

    exp_blocks = []
    for role in experience:
        bullets_html = "".join(f"<li>{html.escape(b)}</li>" for b in role.get("bullets", []))
        exp_blocks.append(f"""
        <div class="role">
          <div class="role-header">
            <span class="role-title">{html.escape(role['title'])}</span>
            <span class="role-dates">{html.escape(role['dates'])}</span>
          </div>
          <div class="role-company">{html.escape(role['company'])}</div>
          <ul>{bullets_html}</ul>
        </div>""")

    earlier_html = "".join(
        f"""
        <p class="earlier-role">
          <strong>{html.escape(er['role'])},</strong>
          <span class="earlier-company">{html.escape(er['company'])}</span>
          <span class="earlier-meta">({html.escape(er['meta'])}):</span>
          {html.escape(er['summary'])}
        </p>"""
        for er in earlier_roles
    )

    projects_html = ""
    if proj_heading and proj_items:
        p_lines = []
        for item in proj_items:
            t_prefix = f"<strong>{html.escape(item['title'])}</strong>: " if item.get("title") else ""
            desc = item.get("description", "")
            if item.get("link_url") and item.get("link_text"):
                p_lines.append(
                    f'<p class="projects-body">{t_prefix}{html.escape(desc.rstrip("."))} | '
                    f'<a href="{html.escape(item["link_url"])}">{html.escape(item["link_text"])}</a>.</p>'
                )
            else:
                p_lines.append(f'<p class="projects-body">{t_prefix}{html.escape(desc)}</p>')
        projects_html = f'<h2 class="projects-heading">{html.escape(proj_heading)}</h2>' + "".join(p_lines)

    right_sections = []
    if technical_stack:
        stack_items_html = "".join(
            f'<p class="stack-item"><strong>{html.escape(k)}:</strong> {html.escape(v)}</p>'
            for k, v in technical_stack
        )
        right_sections.append(f"<h2>{html.escape(technical_stack_heading)}</h2>\n      {stack_items_html}")

    if core_strengths:
        if core_strengths_style == "bullets":
            items_html = "".join(f"<li>{html.escape(s)}</li>" for s in core_strengths)
            right_sections.append(f'<h2>{html.escape(core_strengths_heading)}</h2>\n      <ul class="strengths-list">{items_html}</ul>')
        else:
            strengths_html = " &middot; ".join(html.escape(s) for s in core_strengths)
            right_sections.append(f'<h2>{html.escape(core_strengths_heading)}</h2>\n      <p class="strengths">{strengths_html}</p>')

    if availability:
        avail_parts = []
        if availability.get("headline"):
            avail_parts.append(f'<div class="avail-headline">{html.escape(availability["headline"])}</div>')
        if availability.get("detail"):
            avail_parts.append(f'<div class="avail-detail">{html.escape(availability["detail"])}</div>')
        right_sections.append(f"<h2>{html.escape(availability.get('heading', 'Availability'))}</h2>\n      " + "\n      ".join(avail_parts))

    if certifications:
        certs_html = "".join(
            f'<div class="cert-item"><div class="cert-name">{html.escape(n)}</div>'
            + (f'<div class="cert-meta">{html.escape(m)}</div>' if m else "")
            + "</div>"
            for n, m in certifications
        )
        right_sections.append(f"<h2>{html.escape(certifications_heading)}</h2>\n      {certs_html}")

    if education:
        right_sections.append(
            f"""<h2>{html.escape(education_heading)}</h2>
      <div class="edu-school">{html.escape(education['school'])}</div>
      <div class="edu-program">{html.escape(education.get('program', ''))}</div>
      <div class="edu-meta">{html.escape(education.get('meta', ''))}</div>"""
        )

    summary_html = f'<div class="summary">{html.escape(summary)}</div>' if summary else ""
    doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(doc_title)}</title>
<style>
  @page {{ size: letter; margin: {page_margin}; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: Arial, "Helvetica Neue", Helvetica, sans-serif; color: #{C_DARK}; font-size: {body_fs}; line-height: {body_lh}; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  a {{ color: inherit; text-decoration: none; }}
  header {{ border-bottom: 1.75pt solid #{C_TEAL}; padding-bottom: 6.5pt; margin-bottom: 8pt; }}
  h1 {{ font-size: 21pt; font-weight: 700; color: #{C_TEXT}; line-height: 1.1; margin-bottom: 2.5pt; letter-spacing: -0.2pt; }}
  .headline {{ font-size: 10.5pt; font-weight: 700; color: #{C_TEAL}; margin-bottom: 3.5pt; }}
  .contact {{ font-size: 9.0pt; color: #{C_MUTED}; }}
  .contact .sep {{ margin: 0 3.5pt; color: #{C_MUTED}; }}
  .summary {{ border-left: 2pt solid #{C_TEAL}; padding-left: 8.5pt; margin-bottom: 10pt; font-size: 9.2pt; line-height: 1.42; color: #{C_DARK}; }}
  .columns {{ display: flex; align-items: flex-start; gap: 0; }}
  .col-left {{ width: 66.7%; padding-right: 12.5pt; border-right: 0.6pt solid #E2E8F0; }}
  .col-right {{ width: 33.3%; padding-left: 11.5pt; }}
  h2 {{ font-size: 9.3pt; font-weight: 700; color: #{C_TEAL}; text-transform: uppercase; letter-spacing: 0.45pt; border-bottom: 0.75pt solid #{C_RULE}; padding-bottom: 2.5pt; margin-bottom: 6pt; }}
  .col-right h2:not(:first-child) {{ margin-top: 10.5pt; }}
  .projects-heading {{ margin-top: 9.5pt; }}
  .role {{ margin-bottom: 8.5pt; }}
  .role-header {{ display: flex; justify-content: space-between; align-items: baseline; gap: 6pt; }}
  .role-title {{ font-size: 9.9pt; font-weight: 700; color: #{C_TEXT}; }}
  .role-dates {{ font-size: 8.9pt; font-weight: 700; color: #{C_TEAL}; white-space: nowrap; }}
  .role-company {{ font-size: 9.1pt; font-weight: 700; color: #{C_MUTED}; margin-bottom: 3.5pt; }}
  ul {{ list-style-type: disc; padding-left: 12.5pt; margin: 0; }}
  li {{ margin-bottom: 3.2pt; font-size: 9.1pt; line-height: 1.39; padding-left: 1pt; }}
  li::marker {{ color: #{C_TEAL}; }}
  .earlier-role {{ font-size: 8.95pt; line-height: 1.37; margin-top: 6.5pt; margin-bottom: 2pt; color: #{C_DARK}; }}
  .earlier-role strong {{ color: #{C_TEXT}; }}
  .earlier-company {{ font-weight: 700; color: #{C_MUTED}; }}
  .earlier-meta {{ font-size: 8.55pt; color: #{C_MUTED}; }}
  .projects-body {{ font-size: 9.0pt; line-height: 1.39; color: #{C_DARK}; margin-bottom: 3pt; }}
  .projects-body a {{ color: #{C_TEAL}; font-weight: 700; }}
  .stack-item {{ font-size: 8.95pt; line-height: 1.40; margin-bottom: 5.5pt; }}
  .stack-item strong {{ color: #{C_TEXT}; }}
  .strengths {{ font-size: 8.95pt; line-height: 1.44; color: #{C_DARK}; }}
  .strengths-list {{ padding-left: 11.5pt; margin: 0; }}
  .strengths-list li {{ font-size: 8.95pt; line-height: 1.38; margin-bottom: 3.0pt; color: #{C_DARK}; }}
  .avail-headline {{ font-size: 8.95pt; font-weight: 700; color: #{C_TEXT}; margin-bottom: 2.5pt; }}
  .avail-detail {{ font-size: 8.75pt; line-height: 1.36; color: #{C_DARK}; }}
  .cert-item {{ margin-bottom: 5.5pt; }}
  .cert-name {{ font-size: 8.95pt; font-weight: 700; color: #{C_TEXT}; line-height: 1.32; }}
  .cert-meta {{ font-size: 8.35pt; color: #{C_MUTED}; line-height: 1.34; }}
  .edu-school {{ font-size: 9.2pt; font-weight: 700; color: #{C_TEXT}; margin-bottom: 1.5pt; }}
  .edu-program {{ font-size: 8.8pt; color: #{C_DARK}; margin-bottom: 1.5pt; }}
  .edu-meta {{ font-size: 8.35pt; color: #{C_MUTED}; }}
</style>
</head>
<body>
  <header>
    <h1>{html.escape(name)}</h1>
    <div class="headline">{html.escape(headline)}</div>
    <div class="contact">{contact_bar}</div>
  </header>
  {summary_html}
  <div class="columns">
    <div class="col-left">
      <h2>{html.escape(experience_heading)}</h2>
      {''.join(exp_blocks)}
      {earlier_html}
      {projects_html}
    </div>
    <div class="col-right">
      {''.join(right_sections)}
    </div>
  </div>
</body>
</html>
"""
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(doc_html)
    print(f"Wrote HTML (two-column{', compact' if compact else ''}):", out_html)


# ---------------------------------------------------------------------------
# Headless Chrome PDF Render & pypdf Verification
# ---------------------------------------------------------------------------
def get_pdf_stats(pdf_path):
    """Return (page_count, extracted_char_count) using pypdf."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(pdf_path)
        text = "".join((p.extract_text() or "") for p in reader.pages)
        return len(reader.pages), len(text.strip())
    except ImportError:
        if os.path.exists(PYPDF_FALLBACK_PYTHON) and sys.executable != PYPDF_FALLBACK_PYTHON:
            res = subprocess.run(
                [
                    PYPDF_FALLBACK_PYTHON,
                    "-c",
                    (
                        "import sys; from pypdf import PdfReader; r = PdfReader(sys.argv[1]); "
                        "t = ''.join((p.extract_text() or '') for p in r.pages).strip(); "
                        "print(f'{len(r.pages)} {len(t)}')"
                    ),
                    pdf_path,
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            p_str, c_str = res.stdout.strip().split()
            return int(p_str), int(c_str)
        raise RuntimeError("pypdf is required to verify 1-page PDF layout.")


def render_pdf_chrome(out_html, out_pdf):
    if not os.path.exists(CHROME_BIN):
        raise FileNotFoundError(f"Google Chrome binary not found at: {CHROME_BIN}")

    os.makedirs(os.path.dirname(os.path.abspath(out_pdf)), exist_ok=True)
    os.makedirs(CHROME_PROFILE_DIR, exist_ok=True)

    cmd = [
        CHROME_BIN,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--user-data-dir={CHROME_PROFILE_DIR}",
        f"--print-to-pdf={out_pdf}",
        f"file://{os.path.abspath(out_html)}",
    ]
    subprocess.run(cmd, check=True)


def build_pdf(data, out_html, out_pdf, layout="single"):
    """Render HTML to PDF via Headless Chrome with 1-page compact auto-fit retry & pypdf check."""
    html_fn = build_html_single if layout == "single" else build_html_two_column
    html_fn(data, out_html, compact=False)
    render_pdf_chrome(out_html, out_pdf)
    pages, chars = get_pdf_stats(out_pdf)

    if pages > 1:
        print(f"PDF overflowed to {pages} pages at default density; retrying once with compact CSS...")
        html_fn(data, out_html, compact=True)
        render_pdf_chrome(out_html, out_pdf)
        pages, chars = get_pdf_stats(out_pdf)

    if pages != 1:
        raise RuntimeError(f"Expected 1-page PDF, but {out_pdf} has {pages} pages (even after compact retry).")
    if chars < 500:
        raise RuntimeError(f"PDF text extraction check failed: {out_pdf} has only {chars} chars (expected >= 500).")

    print(f"Wrote PDF: {out_pdf} (verified {pages} page, {chars} chars via pypdf)")


def resolve_out_prefix(raw_prefix):
    """Resolve --out-prefix (relative paths anchor inside WORKSPACE) and strip extensions."""
    cleaned = raw_prefix
    for ext in (".docx", ".pdf"):
        if cleaned.lower().endswith(ext):
            cleaned = cleaned[: -len(ext)]
            break
    if os.path.isabs(cleaned):
        return cleaned
    return os.path.join(WORKSPACE, cleaned)


def parse_args():
    parser = argparse.ArgumentParser(description="Build 1-page resume DOCX and PDF from JSON profile.")
    parser.add_argument(
        "--profile",
        default=DEFAULT_PROFILE,
        help=f"Path to master profile JSON (default: {DEFAULT_PROFILE})",
    )
    parser.add_argument(
        "--override",
        default=None,
        help="Optional path to override JSON deep-merged onto the base profile",
    )
    parser.add_argument(
        "--out-prefix",
        default=DEFAULT_OUT_PREFIX,
        help=f"Output path prefix without extension (default: {DEFAULT_OUT_PREFIX})",
    )
    parser.add_argument(
        "--layout",
        choices=["single", "two-column"],
        default="single",
        help="Resume layout mode (default: single)",
    )
    parser.add_argument(
        "--allow-voice-warnings",
        action="store_true",
        help="Warn instead of failing non-zero when voice_profile.md rules are violated",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    data = load_resume_data(args.profile, args.override)
    audit_voice(data, allow_warnings=args.allow_voice_warnings)

    prefix = resolve_out_prefix(args.out_prefix)
    out_docx = f"{prefix}.docx"
    out_pdf = f"{prefix}.pdf"
    out_html = os.path.join(SCRATCH_DIR, f"{os.path.basename(prefix)}.html")

    if args.layout == "single":
        build_docx_single(data, out_docx)
    else:
        build_docx_two_column(data, out_docx)

    build_pdf(data, out_html, out_pdf, layout=args.layout)
