#!/usr/bin/env python3
"""
Config-driven 1-page cover letter builder (DOCX + PDF) for Job Search OS.

Matches the resume's typography and accent color from job_os.config.json,
reuses contact header details from a master resume profile JSON, and runs
the unified voice_audit.py check before rendering. Stdlib + Chrome + pypdf.
"""

import argparse
import html
import json
import os
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import build_resume as br  # noqa: E402
import voice_audit  # noqa: E402


def build_cover_letter_docx(profile, letter, out_docx, colors, font):
    c_text, c_dark, c_acc, c_mut = colors["text"], colors["dark"], colors["accent"], colors["muted"]
    rels = [("rId1", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles", "styles.xml", None)]
    url_to_rid = {}

    def get_link_rid(url):
        if url not in url_to_rid:
            rid = f"rId{len(rels) + 1}"
            url_to_rid[url] = rid
            rels.append((rid, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", url, "External"))
        return url_to_rid[url]

    body_parts = [
        br.para(br.run(profile["name"], size_pt=19.0, bold=True, color=c_text, font=font), space_after=1.5, line_twips=410, keep_next=True),
        br.para(br.run(profile["headline"], size_pt=9.8, bold=True, color=c_acc, font=font), space_after=2.0, line_twips=235, keep_next=True),
    ]
    contact_runs = []
    for idx, (label, url) in enumerate(br.normalize_contact_items(profile.get("contact_items"))):
        if idx > 0:
            contact_runs.append(br.run("  \u00b7  ", size_pt=8.8, color=c_mut, font=font))
        contact_runs.append(
            br.hlink(get_link_rid(url), label, size_pt=8.8, color=c_mut, font=font)
            if url
            else br.run(label, size_pt=8.8, color=c_mut, font=font)
        )
    header_bdr = f'<w:bottom w:val="single" w:sz="14" w:space="6" w:color="{c_acc}"/>'
    body_parts.append(br.para("".join(contact_runs), space_after=16.0, line_twips=220, borders_xml=header_bdr))

    if letter.get("date"):
        body_parts.append(br.para(br.run(letter["date"], size_pt=10.0, color=c_mut, font=font), space_after=10.0, line_twips=260))

    recipient_lines = [x for x in (letter.get("recipient"), letter.get("company"), letter.get("role_line")) if x]
    for idx, line in enumerate(recipient_lines):
        body_parts.append(
            br.para(
                br.run(line, size_pt=10.0, bold=(idx == 0), color=c_text if idx == 0 else c_dark, font=font),
                space_after=1.5 if idx < len(recipient_lines) - 1 else 12.0,
                line_twips=260,
            )
        )

    salutation = letter.get("salutation") or (f"Hi {letter['recipient']}," if letter.get("recipient") else "Hello Hiring Team,")
    body_parts.append(br.para(br.run(salutation, size_pt=10.2, color=c_text, font=font), space_after=10.0, line_twips=275))

    for p in letter.get("paragraphs", []):
        body_parts.append(br.para(br.run(p, size_pt=10.2, color=c_dark, font=font), space_after=10.0, line_twips=285))

    signoff = letter.get("signoff", "Best,")
    body_parts.append(br.para(br.run(signoff, size_pt=10.2, color=c_dark, font=font), space_before=6.0, space_after=18.0, line_twips=275))
    body_parts.append(br.para(br.run(profile["name"], size_pt=10.4, bold=True, color=c_text, font=font), line_twips=260))

    sect_pr = """
    <w:sectPr>
      <w:pgSz w:w="12240" w:h="15840"/>
      <w:pgMar w:top="864" w:right="1008" w:bottom="864" w:left="1008" w:header="360" w:footer="360" w:gutter="0"/>
    </w:sectPr>
    """
    br._write_docx_zip(out_docx, "".join(body_parts), sect_pr, rels, colors, font)
    print("Wrote Cover Letter DOCX:", out_docx)


def build_cover_letter_html(profile, letter, out_html, colors, font):
    c_text, c_dark, c_acc, c_mut = colors["text"], colors["dark"], colors["accent"], colors["muted"]
    contact_bar = '<span class="sep">&middot;</span>'.join(
        f'<a href="{html.escape(url)}">{html.escape(label)}</a>' if url else html.escape(label)
        for label, url in br.normalize_contact_items(profile.get("contact_items"))
    )
    recipient_lines = [x for x in (letter.get("recipient"), letter.get("company"), letter.get("role_line")) if x]
    recipient_html = "".join(
        f'<div class="recip-line{" bold" if idx == 0 else ""}">{html.escape(line)}</div>'
        for idx, line in enumerate(recipient_lines)
    )
    salutation = letter.get("salutation") or (f"Hi {letter['recipient']}," if letter.get("recipient") else "Hello Hiring Team,")
    paras_html = "".join(f"<p>{html.escape(p)}</p>" for p in letter.get("paragraphs", []))
    signoff = letter.get("signoff", "Best,")
    date_html = f'<div class="date">{html.escape(letter["date"])}</div>' if letter.get("date") else ""
    font_css = f'"{html.escape(font)}", "Helvetica Neue", Arial, Helvetica, sans-serif'

    doc_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(profile["name"])} | Cover Letter</title>
<style>
  @page {{ size: letter; margin: 0.65in 0.72in; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: {font_css}; color: #{c_dark}; font-size: 10.2pt; line-height: 1.48; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  a {{ color: inherit; text-decoration: none; }}
  header {{ border-bottom: 1.75pt solid #{c_acc}; padding-bottom: 6pt; margin-bottom: 20pt; }}
  h1 {{ font-size: 19pt; font-weight: 700; color: #{c_text}; line-height: 1.1; margin-bottom: 2pt; }}
  .headline {{ font-size: 9.8pt; font-weight: 700; color: #{c_acc}; margin-bottom: 2.5pt; }}
  .contact {{ font-size: 8.8pt; color: #{c_mut}; }}
  .sep {{ margin: 0 4pt; }}
  .date {{ color: #{c_mut}; font-size: 9.8pt; margin-bottom: 12pt; }}
  .recipient {{ margin-bottom: 14pt; }}
  .recip-line.bold {{ font-weight: 700; color: #{c_text}; }}
  .salutation {{ color: #{c_text}; margin-bottom: 11pt; }}
  p {{ margin-bottom: 11pt; }}
  .signoff {{ margin-top: 16pt; margin-bottom: 20pt; }}
  .sig-name {{ font-weight: 700; color: #{c_text}; }}
</style>
</head>
<body>
  <header>
    <h1>{html.escape(profile["name"])}</h1>
    <div class="headline">{html.escape(profile["headline"])}</div>
    <div class="contact">{contact_bar}</div>
  </header>
  {date_html}
  <div class="recipient">{recipient_html}</div>
  <div class="salutation">{html.escape(salutation)}</div>
  {paras_html}
  <div class="signoff">{html.escape(signoff)}</div>
  <div class="sig-name">{html.escape(profile["name"])}</div>
</body>
</html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(out_html)), exist_ok=True)
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(doc_html)


def parse_args():
    parser = argparse.ArgumentParser(description="Build 1-page cover letter DOCX and PDF from JSON.")
    parser.add_argument("--config", default=None, help="Path to job_os.config.json")
    parser.add_argument("--workspace", default=None, help="Workspace directory")
    parser.add_argument("--profile", required=True, help="Master resume profile JSON (for header/contact block)")
    parser.add_argument("--letter", required=True, help="Cover letter content JSON")
    parser.add_argument("--out-prefix", required=True, help="Output path prefix without extension")
    parser.add_argument("--voice-rules", default=None, help="Optional path to voice_rules.json")
    parser.add_argument("--chrome-bin", default=None, help="Optional Chrome/Chromium binary override")
    parser.add_argument("--allow-voice-warnings", action="store_true", help="Warn instead of failing on voice violations")
    return parser.parse_args()


def main():
    args = parse_args()
    cfg, ws_root, cfg_path = br.discover_config(config_arg=args.config, workspace_arg=args.workspace)
    rendering = cfg.get("rendering") or {}
    paths_cfg = cfg.get("paths") or {}

    font = rendering.get("font") or br.DEFAULT_FONT
    colors = dict(br.DEFAULT_COLORS)
    colors["accent"] = br.normalize_hex(rendering.get("accent_color"), br.DEFAULT_COLORS["accent"])
    chrome = br.find_chrome_bin(args.chrome_bin or rendering.get("chrome_bin_override"))
    if not chrome:
        raise FileNotFoundError("Chrome/Chromium binary not found. Pass --chrome-bin or set CHROME_BIN.")

    profile = br.load_resume_data(args.profile, ws_root, fallback_dir=paths_cfg.get("local_fallback_profiles_dir"))
    with open(br.resolve_path(args.letter, ws_root), "r", encoding="utf-8") as f:
        letter = json.load(f)

    rules = voice_audit.load_rules(rules_path=args.voice_rules, config_path=cfg_path, workspace=ws_root)
    voice_audit.audit_data(
        {"salutation": letter.get("salutation", ""), "paragraphs": letter.get("paragraphs", [])},
        rules=rules,
        allow_warnings=args.allow_voice_warnings,
    )

    prefix = br.resolve_out_prefix(args.out_prefix, ws_root)
    out_docx = f"{prefix}.docx"
    out_pdf = f"{prefix}.pdf"
    scratch_dir = os.path.join(tempfile.gettempdir(), "job_os_build_cover_letter")
    out_html = os.path.join(scratch_dir, f"{os.path.basename(prefix)}.html")

    build_cover_letter_docx(profile, letter, out_docx, colors, font)
    build_cover_letter_html(profile, letter, out_html, colors, font)
    br.render_pdf_chrome(out_html, out_pdf, chrome)
    pages, chars = br.get_pdf_stats(out_pdf)
    if pages != 1:
        raise RuntimeError(f"Expected 1-page cover letter PDF, got {pages} pages: {out_pdf}")
    print(f"Wrote Cover Letter PDF: {out_pdf} (verified {pages} page, {chars} chars via pypdf)")


if __name__ == "__main__":
    main()
