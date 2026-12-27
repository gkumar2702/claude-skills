"""Tests for the skill's scripts and the repo tools. Run: python3 -m unittest -v"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
import unittest.mock
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "job-search-tracker"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_config  # noqa: E402
import package_skill  # noqa: E402
import search_job_boards as sjb  # noqa: E402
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

    def test_job_discovery_fields_are_checked(self):
        text = FILLED_CONFIG + ("\n## Job discovery\n\n- Target titles: `Data Scientist`\n"
                                "- Minimum fit to add: `Very high`\n"
                                "- Job boards file (optional): `/no/such/boards.txt`\n")
        code, out = run_quiet(check_config.main, ["--config", str(self.write(text))])
        self.assertEqual(code, 0, out)
        self.assertIn("'Minimum fit to add' is 'Very high'", out)
        self.assertIn("does not exist", out)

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

    def test_every_skill_is_found_and_valid(self):
        names = [p.name for p in validate_skill.skill_dirs()]
        self.assertIn("job-search-tracker", names)
        self.assertIn("talk-less", names)
        self.assertIn("full-power", names)
        self.assertIn("youtube-uploader", names)
        self.assertNotIn("tools", names)
        self.assertEqual(validate_skill.validate_all(), [])

    def test_validate_all_reports_a_bad_skill_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Skills\n", encoding="utf-8")
            for name in ("good-skill", "bad-skill"):
                (root / name).mkdir()
            (root / "good-skill" / "SKILL.md").write_text(
                "---\nname: good-skill\ndescription: Fine.\n---\n\nBody\n", encoding="utf-8")
            (root / "bad-skill" / "SKILL.md").write_text(
                "---\nname: other-name\ndescription: Fine.\n---\n\nSee `references/missing.md`.\n",
                encoding="utf-8")
            (root / "notes").mkdir()  # no SKILL.md, so not a skill
            with unittest.mock.patch.object(validate_skill, "REPO_ROOT", root):
                self.assertEqual([p.name for p in validate_skill.skill_dirs(root)], ["bad-skill", "good-skill"])
                errors = validate_skill.validate_all(root)
        self.assertEqual(len(errors), 2, errors)
        self.assertIn("does not match folder 'bad-skill'", errors[0])
        self.assertIn("missing file `references/missing.md`", errors[1])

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
        for start in ("GOCSPX" + "-", "ya29" + ".", "AI" + "za"):
            self.assertTrue(validate_skill.GOOGLE_KEY.search(start + "x" * 35))
        home = "/Users" + "/"
        self.assertTrue(validate_skill.HOME_FOLDER.search(home + "alex/videos"))
        self.assertFalse(validate_skill.HOME_FOLDER.search(home + "you/videos"))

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
        for name in ("client.json", "client_secret_123.json", "token.json", "state.json"):
            self.assertFalse(package_skill.included(Path(name), include_config=True), name)
        self.assertTrue(package_skill.included(Path("assets/project.example.json"), False))

    def test_package_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = package_skill.package(SKILL_DIR, Path(tmp), include_config=False)
            with zipfile.ZipFile(target) as archive:
                names = set(archive.namelist())
        self.assertIn("job-search-tracker/SKILL.md", names)
        self.assertIn("job-search-tracker/scripts/check_config.py", names)
        self.assertNotIn("job-search-tracker/config.md", names)

    def test_package_skills_without_scripts(self):
        for name in ("talk-less", "full-power"):
            with self.subTest(skill=name), tempfile.TemporaryDirectory() as tmp:
                target = package_skill.package(REPO_ROOT / name, Path(tmp), include_config=False)
                with zipfile.ZipFile(target) as zf:
                    names = zf.namelist()
                self.assertEqual(target.name, f"{name}.skill")
                self.assertEqual(names, [f"{name}/SKILL.md"])

    def test_unknown_skill_name_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_quiet(package_skill.main, ["--skill", "no-such-skill", "--out", tmp])
        self.assertEqual(code, 2)
        self.assertIn("talk-less", out)


class SearchJobBoardsTests(unittest.TestCase):
    GREENHOUSE = {"jobs": [
        {"id": 11, "title": "Senior Data Scientist", "location": {"name": "Pune, India"},
         "absolute_url": "https://example.com/jobs/11", "updated_at": "2026-12-01T10:00:00Z"},
        {"id": 12, "title": "Senior Software Engineer", "location": {"name": "Pune"},
         "absolute_url": "https://example.com/jobs/12", "updated_at": "2026-12-01T10:00:00Z"},
        {"id": 13, "title": "Analytics Manager", "location": {"name": "London"},
         "absolute_url": "https://example.com/jobs/13", "updated_at": "2026-12-02T10:00:00Z"},
    ]}
    LEVER = [{"id": "abc", "text": "Lead Data Analyst", "hostedUrl": "https://example.com/abc",
              "createdAt": 1796000000000, "categories": {"location": "Pune", "allLocations": ["Pune", "Remote"]}}]
    ASHBY = {"jobs": [{"id": "x1", "title": "Product Analyst", "location": "Mumbai",
                       "secondaryLocations": [{"location": "Pune"}], "jobUrl": "https://example.com/x1",
                       "publishedAt": "2026-12-05T00:00:00Z",
                       "descriptionHtml": "<p>About us</p><p>Requirements: 5+ years of SQL</p>"}]}
    SMART = {"content": [{"id": "9", "name": "Data Science Intern", "releasedDate": "2026-12-03T00:00:00Z",
                          "location": {"city": "Pune", "country": "in"}}]}

    def test_parsers(self):
        gh = sjb.parse_greenhouse("acme", self.GREENHOUSE)
        self.assertEqual([j.title for j in gh][0], "Senior Data Scientist")
        self.assertEqual(gh[0].posted, "2026-12-01")
        first = sjb.parse_greenhouse("acme", {"jobs": [{"id": 1, "title": "x", "company_name": "Acme Inc",
                                                         "first_published": "2026-11-20T00:00:00Z",
                                                         "updated_at": "2026-12-09T00:00:00Z"}]})[0]
        self.assertEqual((first.company, first.posted), ("Acme Inc", "2026-11-20"))
        self.assertEqual(sjb.Job("x", " InMobi ", "A\n B", "Pune ", "u").company, "InMobi")
        unlisted = {"jobs": [{"id": "u", "title": "Data Analyst", "isListed": False}]}
        self.assertEqual(sjb.parse_ashby("acme", unlisted), [])
        with self.assertRaises(ValueError):
            sjb.parse_lever("acme", {"ok": False})
        lever = sjb.parse_lever("acme", self.LEVER)[0]
        self.assertEqual(lever.location, "Pune; Remote")
        self.assertRegex(lever.posted, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(sjb.parse_ashby("acme", self.ASHBY)[0].location, "Mumbai; Pune")
        sr = sjb.parse_smartrecruiters("Acme", self.SMART)[0]
        self.assertEqual(sr.url, "https://jobs.smartrecruiters.com/Acme/9")
        self.assertEqual(sjb.parse_greenhouse("acme", {}), [])

    def test_filter_by_title_location_and_skip(self):
        jobs = sjb.parse_greenhouse("acme", self.GREENHOUSE) + sjb.parse_smartrecruiters("Acme", self.SMART)
        kept = sjb.filter_jobs(jobs, sjb.DEFAULT_INCLUDE, sjb.DEFAULT_EXCLUDE, "Pune")
        self.assertEqual([j.title for j in kept], ["Senior Data Scientist"])
        for entries in (["11"], ["https://example.com/jobs/11/"], ["Greenhouse 11"]):
            skip = sjb.build_skip(entries)
            self.assertEqual(sjb.filter_jobs(jobs, sjb.DEFAULT_INCLUDE, sjb.DEFAULT_EXCLUDE, "Pune", skip), [],
                             entries)

    def test_skip_ids_are_compared_whole(self):
        job = sjb.Job("greenhouse", "acme", "Data Analyst", "Pune", "https://example.com/jobs/112", job_id="112")
        for entries in (["11"], ["https://example.com/jobs/11"], ["Naukri 1120"]):
            self.assertFalse(sjb.is_skipped(job, sjb.build_skip(entries)), entries)
        lever = sjb.Job("lever", "acme", "Analyst", "Pune", "https://jobs.lever.co/acme/1a2b-3c4d", job_id="1a2b-3c4d")
        self.assertTrue(sjb.is_skipped(lever, sjb.build_skip(["Lever 1a2b-3c4d"])))

    def test_years_and_requirements(self):
        text = ("About us. You have a chance to grow. minimum requirements to be considered are below. "
                "Minimum requirements 7+ years in analytics, 3-5 years leading. 7+ years again.")
        self.assertEqual(sjb.extract_years(text), "7+ years, 3-5 years")
        self.assertTrue(sjb.requirements_excerpt(text).startswith("Minimum requirements 7+"))
        self.assertTrue(sjb.requirements_excerpt("no heading here").startswith("no heading"))
        self.assertEqual(sjb.to_text("&lt;p&gt;A&amp;B&lt;/p&gt;<br>C"), "A&B C")

    def test_read_boards(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.txt"
            good.write_text("# comment\ngreenhouse:acme\n\nLever:beta  # trailing\n", encoding="utf-8")
            self.assertEqual(sjb.read_boards(good), [("greenhouse", "acme"), ("lever", "beta")])
            bad = Path(tmp) / "bad.txt"
            bad.write_text("workday:acme\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                sjb.read_boards(bad)
            with redirect_stderr(io.StringIO()) as err:
                code, _ = run_quiet(sjb.main, ["--boards", str(bad)])
            self.assertEqual(code, 2)
            self.assertIn("expected provider:slug", err.getvalue())

    def test_run_with_fake_fetch(self):
        responses = {
            sjb.list_url("greenhouse", "acme"): self.GREENHOUSE,
            "https://boards-api.greenhouse.io/v1/boards/acme/jobs/11?content=true":
                {"content": "&lt;p&gt;Requirements: 6+ years of Python&lt;/p&gt;"},
            sjb.list_url("ashby", "beta"): self.ASHBY,
        }

        def fetch(url):
            if url not in responses:
                raise OSError("404")
            return responses[url]

        log = io.StringIO()
        jobs = sjb.run([("greenhouse", "acme"), ("ashby", "beta"), ("lever", "gone")],
                       sjb.DEFAULT_INCLUDE, sjb.DEFAULT_EXCLUDE, "Pune", set(), True, 0, fetch=fetch, log=log)
        self.assertEqual([j.title for j in jobs], ["Senior Data Scientist", "Product Analyst"])
        self.assertEqual(jobs[0].years, "6+ years")
        self.assertTrue(jobs[1].requirements.startswith("Requirements: 5+ years"))
        self.assertIn("skipped lever:gone", log.getvalue())

    def test_run_survives_bad_payloads_and_dedupes(self):
        responses = {
            sjb.list_url("lever", "odd"): {"ok": False},
            sjb.list_url("greenhouse", "weird"): {"jobs": "not a list"},
            sjb.list_url("greenhouse", "acme"): self.GREENHOUSE,
        }
        log = io.StringIO()
        jobs = sjb.run([("lever", "odd"), ("greenhouse", "weird"), ("greenhouse", "acme"), ("greenhouse", "acme")],
                       sjb.DEFAULT_INCLUDE, sjb.DEFAULT_EXCLUDE, "Pune", None, False, 0,
                       fetch=responses.__getitem__, log=log)
        self.assertEqual([j.title for j in jobs], ["Senior Data Scientist"])
        self.assertIn("skipped lever:odd", log.getvalue())
        self.assertIn("skipped greenhouse:weird", log.getvalue())

    def test_smartrecruiters_pages_are_merged(self):
        base = sjb.list_url("smartrecruiters", "Acme")
        page = lambda start, n: [{"id": str(i), "name": "Data Analyst", "location": {"city": "Pune"}}
                                 for i in range(start, start + n)]
        responses = {base: {"totalFound": 135, "content": page(0, 100)},
                     base + "&offset=100": {"totalFound": 135, "content": page(100, 35)}}
        data = sjb.fetch_board("smartrecruiters", "Acme", responses.__getitem__)
        self.assertEqual(len(data["content"]), 135)
        self.assertEqual(len(sjb.parse_smartrecruiters("Acme", data)), 135)

    def test_fetch_retries_rate_limits(self):
        import urllib.error
        from email.message import Message
        headers = Message()
        headers["Retry-After"] = "1"
        limited = urllib.error.HTTPError("u", 429, "Too Many Requests", headers, None)
        body = io.BytesIO(b'{"jobs": []}')
        waits = []
        with unittest.mock.patch("urllib.request.urlopen", side_effect=[limited, body]):
            self.assertEqual(sjb.fetch_json("https://example.com", sleep=waits.append), {"jobs": []})
        self.assertEqual(waits, [1.0])
        not_found = urllib.error.HTTPError("u", 404, "Not Found", Message(), None)
        with unittest.mock.patch("urllib.request.urlopen", side_effect=[not_found]):
            with self.assertRaises(urllib.error.HTTPError):
                sjb.fetch_json("https://example.com", sleep=waits.append)

    def test_main_prints_tab_separated_rows(self):
        job = sjb.Job("lever", "acme", "Lead\tData Analyst", "Pune", "https://example.com/a", years="5+ years",
                      requirements="Needs\nSQL")
        with tempfile.TemporaryDirectory() as tmp:
            boards = Path(tmp) / "b.txt"
            boards.write_text("lever:acme\n", encoding="utf-8")
            with unittest.mock.patch.object(sjb, "run", return_value=[job]), redirect_stderr(io.StringIO()):
                code, out = run_quiet(sjb.main, ["--boards", str(boards), "--details"])
        self.assertEqual(code, 0)
        self.assertEqual(out.strip().split("\t"),
                         ["lever", "acme", "Lead Data Analyst", "Pune", "", "https://example.com/a", "5+ years", "Needs SQL"])


if __name__ == "__main__":
    unittest.main()
