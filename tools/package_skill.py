#!/usr/bin/env python3
"""Package each skill as a .skill file (a zip) for uploading to Claude apps.

Runs the validator first. Leaves out caches, OS files, evals and sign-in files. Leaves out
config.md unless --include-config is given: include it only for a private
upload to your own account, never in a file you share.

Usage: python3 tools/package_skill.py [--skill NAME] [--include-config] [--out DIR]
(default: every skill folder in the repo)
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_skill import REPO_ROOT, skill_dirs, validate, validate_all  # noqa: E402

EXCLUDE_NAMES = {".DS_Store", "__pycache__", ".pytest_cache", ".gitignore"}
# Sign-in files of youtube-uploader belong in ~/.config; never pack a stray copy.
SECRET_FILE = re.compile(r"(client|client_secret.*|token|state)\.json")
EXCLUDE_ROOT_DIRS = {"evals"}


def included(rel: Path, include_config: bool) -> bool:
    if any(part in EXCLUDE_NAMES for part in rel.parts) or rel.suffix == ".pyc" or SECRET_FILE.fullmatch(rel.name):
        return False
    if rel.parts[0] in EXCLUDE_ROOT_DIRS:
        return False
    if rel == Path("config.md") and not include_config:
        return False
    return True


def package(skill_dir: Path, out_dir: Path, include_config: bool) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{skill_dir.name}.skill"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(skill_dir.rglob("*")):
            rel = path.relative_to(skill_dir)
            if path.is_file() and included(rel, include_config):
                archive.write(path, Path(skill_dir.name) / rel)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--include-config", action="store_true",
                        help="include config.md (private uploads only)")
    parser.add_argument("--skill", help="package only this skill folder (default: all)")
    parser.add_argument("--out", default=str(REPO_ROOT / "dist"), help="output folder (default dist/)")
    args = parser.parse_args(argv)

    if args.skill:
        skills = [REPO_ROOT / args.skill]
        if not (skills[0] / "SKILL.md").is_file():
            known = ", ".join(p.name for p in skill_dirs())
            print(f"ERROR: no skill folder named {args.skill!r} (known: {known})")
            return 2
        errors = validate(skills[0])
    else:
        skills = skill_dirs()
        errors = validate_all()
    if errors:
        for message in errors:
            print(f"ERROR: {message}")
        print("Fix the problems above before packaging.")
        return 1

    for skill_dir in skills:
        target = package(skill_dir, Path(args.out), args.include_config)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
        print(f"Wrote {target} ({len(names)} files)")
        for name in names:
            print(f"  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
