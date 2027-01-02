#!/usr/bin/env python3
"""
Clean plugin payload installer for Job Search OS.

Syncs only the runtime plugin payload (manifest, docs, assets, rules, templates,
skills, scripts) to the target Antigravity plugins directory, excluding .git/,
.agents/, tests/, PLAN.md, __pycache__/, .DS_Store, and *.pyc/*.pyo files.
Supports --dry-run. Stdlib only.
"""

import argparse
import json
import os
import shutil
import sys

PAYLOAD_FILES = ("plugin.json", "README.md", "LICENSE")
PAYLOAD_DIRS = ("assets", "rules", "templates", "skills", "scripts")
SKIP_DIR_NAMES = {"__pycache__", ".git", ".agents", ".pytest_cache"}
SKIP_FILE_NAMES = {".DS_Store"}
SKIP_SUFFIXES = (".pyc", ".pyo")
DEFAULT_TARGET = os.path.expanduser("~/.gemini/config/plugins/job-search-os")


def _collect_payload_files(source_dir):
    """Return sorted dict of rel_path -> abs_path for all allowed plugin payload files."""
    files = {}
    for name in PAYLOAD_FILES:
        src = os.path.join(source_dir, name)
        if os.path.isfile(src):
            files[name] = src

    for dname in PAYLOAD_DIRS:
        root = os.path.join(source_dir, dname)
        if not os.path.isdir(root):
            continue
        for cur_dir, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES)
            for fname in sorted(filenames):
                if fname in SKIP_FILE_NAMES or fname.endswith(SKIP_SUFFIXES):
                    continue
                full = os.path.join(cur_dir, fname)
                if not os.path.isfile(full):
                    continue
                rel = os.path.relpath(full, source_dir).replace(os.sep, "/")
                files[rel] = full
    return files


def _collect_target_files(target_dir):
    """Return sorted dict of rel_path -> abs_path for all existing files inside target_dir."""
    files = {}
    if not os.path.isdir(target_dir):
        return files
    for cur_dir, _dirnames, filenames in os.walk(target_dir):
        for fname in sorted(filenames):
            full = os.path.join(cur_dir, fname)
            if os.path.isfile(full):
                rel = os.path.relpath(full, target_dir).replace(os.sep, "/")
                files[rel] = full
    return files


def _files_equal(path_a, path_b):
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        return fa.read() == fb.read()


def _prune_empty_dirs(target_dir):
    if not os.path.isdir(target_dir):
        return
    for cur_dir, dirnames, filenames in os.walk(target_dir, topdown=False):
        if os.path.realpath(cur_dir) == os.path.realpath(target_dir):
            continue
        if os.path.basename(cur_dir) in SKIP_DIR_NAMES:
            shutil.rmtree(cur_dir, ignore_errors=True)
            continue
        if not dirnames and not filenames:
            try:
                os.rmdir(cur_dir)
            except OSError:
                pass
        elif not os.listdir(cur_dir):
            try:
                os.rmdir(cur_dir)
            except OSError:
                pass


def sync_plugin(source_dir, target_dir, dry_run=False):
    """Sync the clean plugin payload from source_dir into target_dir."""
    src_abs = os.path.abspath(source_dir)
    dst_abs = os.path.abspath(target_dir)

    manifest = os.path.join(src_abs, "plugin.json")
    if not os.path.isfile(manifest):
        raise FileNotFoundError(f"plugin.json not found in source directory: {src_abs}")
    if os.path.realpath(src_abs) == os.path.realpath(dst_abs):
        raise ValueError("Source and target directories must be different.")

    src_files = _collect_payload_files(src_abs)
    dst_files = _collect_target_files(dst_abs)

    added = []
    updated = []
    unchanged = []
    removed = sorted(rel for rel in dst_files if rel not in src_files)

    for rel in sorted(src_files):
        if rel not in dst_files:
            added.append(rel)
        elif _files_equal(src_files[rel], dst_files[rel]):
            unchanged.append(rel)
        else:
            updated.append(rel)

    if not dry_run:
        os.makedirs(dst_abs, exist_ok=True)
        for rel in added + updated:
            dst_path = os.path.join(dst_abs, rel)
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            shutil.copy2(src_files[rel], dst_path)
        for rel in removed:
            try:
                os.remove(dst_files[rel])
            except FileNotFoundError:
                pass
        _prune_empty_dirs(dst_abs)

    return {
        "source": src_abs,
        "target": dst_abs,
        "dry_run": dry_run,
        "added": added,
        "updated": updated,
        "unchanged": unchanged,
        "removed": removed,
    }


def main(argv=None):
    default_source = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description="Install or sync the clean Job Search OS plugin payload.")
    parser.add_argument("--source", default=default_source, help="Source plugin repository directory")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="Destination plugin directory")
    parser.add_argument("--dry-run", action="store_true", help="Report planned changes without writing")
    args = parser.parse_args(argv)

    summary = sync_plugin(args.source, args.target, dry_run=args.dry_run)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
