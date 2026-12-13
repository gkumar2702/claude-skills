#!/usr/bin/env python3
"""Find the job-search config and report fields that are still unfilled.

Lookup order: --config PATH, $JOB_SEARCH_CONFIG,
~/.config/job-search-tracker/config.md, then config.md next to SKILL.md.

Exit codes: 0 = all required fields filled, 1 = required fields missing,
2 = no config file found.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
USER_CONFIG = Path("~/.config/job-search-tracker/config.md").expanduser()

# A placeholder is <...> starting with a letter or digit, e.g. <TRACKER_SHEET_ID> or
# <you@gmail.com>. "< > [ ]" in prose does not match.
PLACEHOLDER = re.compile(r"<[A-Za-z0-9][^<>\n]*>")
# Google Drive file IDs: long URL-safe strings.
DRIVE_ID = re.compile(r"^[A-Za-z0-9_-]{25,}$")
FIELD_LINE = re.compile(r"^\s*-\s+([^:`]+?):\s*(.*)$")
TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")

REQUIRED_FIELDS = (
    "Tracker sheet ID",
    "Tracker tab",
    "Gmail addresses",
    "Preferred locations",
    "Most general resume (used for fit ratings)",
)
OPTIONAL_FIELDS = (
    "Sweep report sheet ID (optional)",
    "WhatsApp self chat name",
    "Years of experience",
    "Current title and employer",
    "Reminder app",
    "Calendar",
    "Study notes folder (optional)",
    "Summary limit",
    "Target titles",
    "Minimum fit to add",
    "Job boards file (optional)",
)
ID_FIELDS = ("Tracker sheet ID", "Sweep report sheet ID (optional)")
FIT_RATINGS = ("High", "Medium-High", "Medium", "Medium-Low", "Low")


@dataclass
class Config:
    path: Path
    fields: dict[str, str] = field(default_factory=dict)
    resume_docs: dict[str, str] = field(default_factory=dict)
    sections: dict[str, list[str]] = field(default_factory=dict)


def clean(value: str) -> str:
    """Strip surrounding whitespace and Markdown code backticks."""
    return value.strip().strip("`").strip()


def is_filled(value: str) -> bool:
    return bool(value) and not PLACEHOLDER.search(value)


def find_config(explicit: str | None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env = os.environ.get("JOB_SEARCH_CONFIG")
    if env:
        candidates.append(Path(env).expanduser())
    candidates += [USER_CONFIG, SKILL_DIR / "config.md"]
    for path in candidates:
        if path.is_file():
            return path
    return None


def parse(path: Path) -> Config:
    config = Config(path=path)
    section = ""
    in_code = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            config.sections.setdefault(section, [])
            continue
        match = FIELD_LINE.match(line)
        if match and match.group(1).strip() in REQUIRED_FIELDS + OPTIONAL_FIELDS:
            config.fields[match.group(1).strip()] = clean(match.group(2))
            continue
        row = TABLE_ROW.match(line)
        if row and section == "Resume docs":
            cells = [clean(c) for c in row.group(1).split("|")]
            if len(cells) == 2 and cells[0] not in ("Role type",) and not set(cells[0]) <= {"-", ":"}:
                config.resume_docs[cells[0]] = cells[1]
            continue
        if section and line.lstrip().startswith("- "):
            config.sections[section].append(clean(line.lstrip()[2:]))
    return config


def problems(config: Config) -> tuple[list[str], list[str]]:
    """Return (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    for name in REQUIRED_FIELDS:
        value = config.fields.get(name, "")
        if not is_filled(value):
            errors.append(f"'{name}' is not filled in")
    for name in OPTIONAL_FIELDS:
        value = config.fields.get(name)
        if value is not None and value and not is_filled(value):
            warnings.append(f"'{name}' still has a placeholder; fill it in or delete the line")

    for name in ID_FIELDS:
        value = config.fields.get(name, "")
        if is_filled(value) and not DRIVE_ID.match(value):
            errors.append(f"'{name}' does not look like a Google file ID: {value!r}")

    filled_docs = {k: v for k, v in config.resume_docs.items() if is_filled(v)}
    if not filled_docs:
        errors.append("no resume doc ID is filled in under 'Resume docs'")
    for role, doc_id in filled_docs.items():
        if not DRIVE_ID.match(doc_id):
            errors.append(f"resume doc for '{role}' does not look like a Google file ID: {doc_id!r}")
    for role, doc_id in config.resume_docs.items():
        if not is_filled(doc_id):
            warnings.append(f"resume doc for '{role}' is a placeholder; fill it in or delete the row")

    general = config.fields.get("Most general resume (used for fit ratings)", "")
    if is_filled(general) and filled_docs and general not in filled_docs:
        errors.append(
            f"'Most general resume' is {general!r}, which is not a filled row in 'Resume docs' "
            f"({', '.join(filled_docs)})"
        )

    min_fit = config.fields.get("Minimum fit to add", "")
    if is_filled(min_fit) and min_fit not in FIT_RATINGS:
        warnings.append(f"'Minimum fit to add' is {min_fit!r}; use one of {', '.join(FIT_RATINGS)}")
    boards = config.fields.get("Job boards file (optional)", "")
    if is_filled(boards) and not Path(boards).expanduser().is_file():
        warnings.append(f"'Job boards file (optional)' points to {boards!r}, which does not exist; "
                        "copy assets/job-boards.example.txt there or delete the line")

    claims = [c for c in config.sections.get("What you may claim", []) if is_filled(c)]
    if not claims:
        errors.append("'What you may claim' has no filled items")
    for section in ("What you may claim", "Never claim unless you confirm", "Standing preferences"):
        if any(not is_filled(item) for item in config.sections.get(section, [])):
            warnings.append(f"'{section}' still has placeholder items; replace or delete them")

    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", help="path to config.md (overrides the lookup order)")
    args = parser.parse_args(argv)

    path = find_config(args.config)
    if path is None:
        print("No config found. Looked in --config, $JOB_SEARCH_CONFIG, "
              f"{USER_CONFIG} and {SKILL_DIR / 'config.md'}.")
        print(f"Create one: mkdir -p {USER_CONFIG.parent} && "
              f"cp {SKILL_DIR / 'config.example.md'} {USER_CONFIG}")
        return 2

    config = parse(path)
    errors, warnings = problems(config)
    print(f"Config: {path}")
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"WARNING: {message}")
    if errors:
        print(f"{len(errors)} required field(s) missing.")
        return 1
    print("OK: all required fields are filled in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
