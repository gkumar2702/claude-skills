#!/usr/bin/env python3
"""Validate the skill folders before committing or packaging.

A skill folder is any top-level folder of the repo that holds a SKILL.md.

Checks:
  * exactly one SKILL.md, with valid frontmatter (allowed keys, kebab-case
    name matching the folder, description and compatibility length limits,
    no angle brackets in the description)
  * SKILL.md body under 500 lines
  * every file path mentioned in backticks or Markdown links exists
  * no personal data in tracked files: real email addresses, Google file IDs,
    phone numbers, Google keys, home folders with a user name, or a config.md
    inside the skill folder

Usage: python3 tools/validate_skill.py [SKILL_DIR]   (default: every skill folder)
Exit code 0 = valid, 1 = problems found.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
MAX_NAME = 64
MAX_DESCRIPTION = 1024
MAX_COMPATIBILITY = 500
MAX_BODY_LINES = 500

TEXT_SUFFIXES = {".md", ".py", ".csv", ".txt", ".yml", ".yaml", ".json", ".toml", ""}
# Backticked relative paths such as `references/tracker.md` or `scripts/x.py`.
PATH_REF = re.compile(r"`((?:references|scripts|assets)/[A-Za-z0-9_./-]+)`")
MD_LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAILS = {
    "noreply@anthropic.com",
    "jobs-noreply@linkedin.com",
    "you@gmail.com",
    "y.o.u@gmail.com",
}
GOOGLE_ID = re.compile(r"(?<![A-Za-z0-9_-])1[A-Za-z0-9_-]{32,43}(?![A-Za-z0-9_-])")
PHONE = re.compile(r"\+\d{1,3}[\s-]?\d{5}[\s-]?\d{5}|\+\d{11,13}\b")

GOOGLE_KEY = re.compile(r"GOCSPX-[A-Za-z0-9_-]{10,}|ya29\.[A-Za-z0-9_-]{10,}|AIza[A-Za-z0-9_-]{30,}")
HOME_FOLDER = re.compile(r"/(?:Users|home)/(?!you/|name/|user/|runner/)[A-Za-z0-9._-]+/")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str] | None:
    """Parse simple `key: value` YAML frontmatter. Returns (fields, body)."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    fields: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line.strip() or line.startswith((" ", "\t", "#")):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key.strip()] = value
    body = text[end + 4:].lstrip("\n")
    return fields, body


def tracked_files(root: Path) -> list[Path]:
    """Files git would commit (tracked or untracked-but-not-ignored)."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout
        return [root / line for line in out.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]


def check_frontmatter(skill_dir: Path, errors: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    parsed = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
    if parsed is None:
        errors.append("SKILL.md: missing or unterminated YAML frontmatter")
        return
    fields, body = parsed

    unknown = set(fields) - ALLOWED_KEYS
    if unknown:
        errors.append(f"SKILL.md: unexpected frontmatter keys: {', '.join(sorted(unknown))}")

    name = fields.get("name", "")
    if not name:
        errors.append("SKILL.md: 'name' is missing")
    else:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            errors.append(f"SKILL.md: name {name!r} must be kebab-case")
        if len(name) > MAX_NAME:
            errors.append(f"SKILL.md: name is {len(name)} characters (max {MAX_NAME})")
        if name != skill_dir.name:
            errors.append(f"SKILL.md: name {name!r} does not match folder {skill_dir.name!r}")

    description = fields.get("description", "")
    if not description:
        errors.append("SKILL.md: 'description' is missing")
    else:
        if len(description) > MAX_DESCRIPTION:
            errors.append(f"SKILL.md: description is {len(description)} characters (max {MAX_DESCRIPTION})")
        if "<" in description or ">" in description:
            errors.append("SKILL.md: description cannot contain angle brackets")

    compatibility = fields.get("compatibility", "")
    if len(compatibility) > MAX_COMPATIBILITY:
        errors.append(f"SKILL.md: compatibility is {len(compatibility)} characters (max {MAX_COMPATIBILITY})")

    body_lines = len(body.splitlines())
    if body_lines > MAX_BODY_LINES:
        errors.append(f"SKILL.md: body is {body_lines} lines (keep it under {MAX_BODY_LINES})")


def check_references(skill_dir: Path, files: list[Path], errors: list[str]) -> None:
    for path in files:
        if path.suffix != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(REPO_ROOT)
        for ref in PATH_REF.findall(text):
            # Paths are written relative to the skill folder; reference files
            # may also name siblings by bare file name.
            if not (skill_dir / ref).exists():
                errors.append(f"{rel}: refers to missing file `{ref}`")
        for link in MD_LINK.findall(text):
            if re.match(r"[a-z]+:", link) or link.startswith("/"):
                continue
            if not (path.parent / link).exists():
                errors.append(f"{rel}: broken link ({link})")


def check_privacy(skill_dir: Path, files: list[Path], errors: list[str]) -> None:
    if (skill_dir / "config.md") in files:
        errors.append(f"{(skill_dir / 'config.md').relative_to(REPO_ROOT)}: personal config would be committed; "
                      "it must stay git-ignored")
    for path in files:
        if path.suffix not in TEXT_SUFFIXES or path.name == "validate_skill.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(REPO_ROOT)
        for number, line in enumerate(text.splitlines(), 1):
            for email in EMAIL.findall(line):
                if email.lower() not in ALLOWED_EMAILS and not email.lower().endswith("@example.com"):
                    errors.append(f"{rel}:{number}: email address {email!r} (use a placeholder)")
            if GOOGLE_ID.search(line):
                errors.append(f"{rel}:{number}: looks like a Google file ID (use a placeholder)")
            if PHONE.search(line):
                errors.append(f"{rel}:{number}: looks like a phone number")
            if GOOGLE_KEY.search(line):
                errors.append(f"{rel}:{number}: looks like a Google key or access token")
            if HOME_FOLDER.search(line):
                errors.append(f"{rel}:{number}: home folder with a user name (use ~ or /home/you/)")


def skill_dirs(root: Path = REPO_ROOT) -> list[Path]:
    """Top-level folders that hold a SKILL.md, sorted by name."""
    return sorted(p for p in root.iterdir()
                  if p.is_dir() and not p.name.startswith(".") and (p / "SKILL.md").is_file())


def validate_skill_dir(skill_dir: Path, files: list[Path]) -> list[str]:
    """Format and file-reference checks for one skill folder."""
    errors: list[str] = []
    skill_md_files = list(skill_dir.rglob("SKILL.md"))
    if skill_md_files != [skill_dir / "SKILL.md"]:
        errors.append(f"expected exactly one SKILL.md at {skill_dir.name}/SKILL.md, "
                      f"found {len(skill_md_files)}")
        if not (skill_dir / "SKILL.md").exists():
            return errors
    skill_files = [f for f in files if skill_dir in f.parents]
    check_frontmatter(skill_dir, errors)
    check_references(skill_dir, skill_files, errors)
    return errors


def validate_all(root: Path = REPO_ROOT) -> list[str]:
    """Check every skill folder, the README's links, and the whole repo for personal data."""
    files = tracked_files(root)
    errors: list[str] = []
    skills = skill_dirs(root)
    if not skills:
        errors.append("no skill folders found (a top-level folder with a SKILL.md)")
    for skill_dir in skills:
        errors += validate_skill_dir(skill_dir, files)
        check_privacy(skill_dir, files, errors)
    check_references(root, [root / "README.md"], errors)
    # check_privacy scans the whole repo once per skill; report each problem once.
    return list(dict.fromkeys(errors))


def validate(skill_dir: Path) -> list[str]:
    """Check one skill folder, plus the README's links and the repo for personal data."""
    files = tracked_files(REPO_ROOT)
    errors = validate_skill_dir(skill_dir, files)
    if not (skill_dir / "SKILL.md").exists():
        return errors
    check_references(skill_dir, [REPO_ROOT / "README.md"], errors)
    check_privacy(skill_dir, files, errors)
    return errors


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        skill_dir = Path(argv[0]).resolve()
        errors, names = validate(skill_dir), [skill_dir.name]
    else:
        errors, names = validate_all(), [p.name for p in skill_dirs()]
    for message in errors:
        print(f"ERROR: {message}")
    if errors:
        print(f"{len(errors)} problem(s) found.")
        return 1
    print(f"OK: {', '.join(names)} valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
