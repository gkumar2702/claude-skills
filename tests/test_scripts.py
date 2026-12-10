"""Tests for the skill's scripts and the repo tools. Run: python3 -m unittest -v"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "job-search-tracker"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_config  # noqa: E402
import package_skill  # noqa: E402
import summary_fit  # noqa: E402
import validate_skill  # noqa: E402

SHEET_ID = "A" * 44
DOC_ID = "B" * 44

FILLED_CONFIG = f"""# Job search config

```bash
python3 scripts/check_config.py
```

## Tracker

- Tracker sheet ID: `{SHEET_ID}`
- Tracker tab: `Applications`

## You

- Gmail addresses: `alex@example.com`
- Preferred locations: `Pune`
- Years of experience: `6`

## Resume docs

| Role type | Doc ID |
|---|---|
| Data scientist | `{DOC_ID}` |

- Most general resume (used for fit ratings): `Data scientist`
- Summary limit: `8 lines, 600 characters`

## What you may claim

- `Python, SQL`

## Never claim unless you confirm

- `Kubernetes`
"""


def run_quiet(func, *args):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = func(*args)
    return code, buffer.getvalue()


class CheckConfigTests(unittest.TestCase):
    def write(self, text: str) -> Path:
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_filled_config_passes(self):
        code, out = run_quiet(check_config.main, ["--config", str(self.write(FILLED_CONFIG))])
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)

    def test_example_config_reports_every_required_field(self):
        code, out = run_quiet(check_config.main, ["--config", str(SKILL_DIR / "config.example.md")])
        self.assertEqual(code, 1)
        for name in ("Tracker sheet ID", "Gmail addresses", "Preferred locations", "Most general resume"):
            self.assertIn(name, out)
        self.assertIn("no resume doc ID", out)
        self.assertIn("'What you may claim' has no filled items", out)

    def test_digit_placeholder_is_flagged(self):
        text = FILLED_CONFIG.replace("8 lines, 600 characters", "<8 lines, 600 characters>")
        _, out = run_quiet(check_config.main, ["--config", str(self.write(text))])
        self.assertIn("'Summary limit' still has a placeholder", out)

    def test_bad_sheet_id_is_an_error(self):
        text = FILLED_CONFIG.replace(SHEET_ID, "https://docs.google.com/spreadsheets/d/x/edit")
        code, out = run_quiet(check_config.main, ["--config", str(self.write(text))])
        self.assertEqual(code, 1)
        self.assertIn("does not look like a Google file ID", out)

    def test_general_resume_must_be_a_filled_row(self):
        text = FILLED_CONFIG.replace("`Data scientist`\n- Summary", "`Analyst`\n- Summary")
        code, out = run_quiet(check_config.main, ["--config", str(self.write(text))])
        self.assertEqual(code, 1)
        self.assertIn("'Analyst'", out)

    def test_code_blocks_and_prose_brackets_are_ignored(self):
        text = FILLED_CONFIG + "\n## Standing preferences\n\n- `Workday rejects < > [ ] characters`\n"
        code, out = run_quiet(check_config.main, ["--config", str(self.write(text))])
        self.assertEqual(code, 0, out)

    def test_missing_config_exits_2(self):
        with unittest.mock.patch.object(check_config, "find_config", return_value=None):
            code, out = run_quiet(check_config.main, [])
        self.assertEqual(code, 2)
        self.assertIn("No config found", out)


class SummaryFitTests(unittest.TestCase):
    def test_measure_collapses_whitespace(self):
        self.assertEqual(summary_fit.measure("a  b\n c", 80), (5, 1))

    def test_empty_text(self):
        self.assertEqual(summary_fit.measure("   ", 80), (0, 0))

    def test_fits(self):
        code, out = run_quiet(summary_fit.main, ["short summary"])
        self.assertEqual(code, 0)
        self.assertIn("OK", out)

    def test_too_many_characters(self):
        code, out = run_quiet(summary_fit.main, ["--max-chars", "10", "this is longer than ten"])
        self.assertEqual(code, 1)
        self.assertIn("characters over", out)

    def test_too_many_lines(self):
        text = "word " * 100
        code, out = run_quiet(summary_fit.main, ["--max-lines", "2", "--max-chars", "10000", text])
        self.assertEqual(code, 1)
        self.assertIn("line(s) over", out)


class ValidateSkillTests(unittest.TestCase):
    def test_repo_skill_is_valid(self):
        self.assertEqual(validate_skill.validate(SKILL_DIR), [])

    def test_frontmatter_parsing(self):
        fields, body = validate_skill.parse_frontmatter('---\nname: x\ndescription: "a: b"\n---\n\nBody\n')
        self.assertEqual(fields, {"name": "x", "description": "a: b"})
        self.assertEqual(body, "Body\n")
        self.assertIsNone(validate_skill.parse_frontmatter("no frontmatter"))

    def test_privacy_patterns(self):
        # Samples are assembled at runtime so this file doesn't trip the scan.
        at = "@"
        self.assertTrue(validate_skill.EMAIL.search(f"write to alex.doe{at}gmail.com"))
        self.assertTrue(validate_skill.GOOGLE_ID.search("doc 1" + "a" * 43 + " here"))
        self.assertFalse(validate_skill.GOOGLE_ID.search("`<DOC_ID>`"))
        plus = "+"
        self.assertTrue(validate_skill.PHONE.search(f"call {plus}91 98765 43210"))
        self.assertTrue(validate_skill.PHONE.search(f"{plus}919876543210"))

    def test_bad_frontmatter_is_reported(self):
        with tempfile.TemporaryDirectory(dir=REPO_ROOT) as tmp:
            skill = Path(tmp) / "Bad_Name"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: Bad_Name\ndescription: uses <brackets>\nextra: 1\n---\n\nBody\n",
                encoding="utf-8",
            )
            errors = validate_skill.validate(skill)
        joined = "\n".join(errors)
        self.assertIn("kebab-case", joined)
        self.assertIn("angle brackets", joined)
        self.assertIn("unexpected frontmatter keys: extra", joined)


class PackageTests(unittest.TestCase):
    def test_package_excludes_config_and_caches(self):
        self.assertFalse(package_skill.included(Path("config.md"), include_config=False))
        self.assertTrue(package_skill.included(Path("config.md"), include_config=True))
        self.assertFalse(package_skill.included(Path("scripts/__pycache__/x.pyc"), False))
        self.assertFalse(package_skill.included(Path("evals/case/prompt.md"), False))
        self.assertTrue(package_skill.included(Path("references/tracker.md"), False))

    def test_package_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = package_skill.package(SKILL_DIR, Path(tmp), include_config=False)
            with zipfile.ZipFile(target) as archive:
                names = set(archive.namelist())
        self.assertIn("job-search-tracker/SKILL.md", names)
        self.assertIn("job-search-tracker/scripts/check_config.py", names)
        self.assertNotIn("job-search-tracker/config.md", names)


if __name__ == "__main__":
    unittest.main()
