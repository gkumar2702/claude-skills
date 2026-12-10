# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-10

### Added

- `scripts/check_config.py`: finds the config (`$JOB_SEARCH_CONFIG`, `~/.config/job-search-tracker/config.md`, or next to `SKILL.md`) and reports unfilled or malformed fields.
- `scripts/summary_fit.py`: checks a resume summary against a character and estimated line limit.
- `assets/tracker-template.csv`: header row for a new tracker sheet.
- `tools/validate_skill.py`: frontmatter, file-reference and privacy checks.
- `tools/package_skill.py`: builds a `.skill` file without `config.md` unless asked.
- Unit tests, a Makefile and a GitHub Actions workflow (Python 3.11 and 3.14; the scripts also run on 3.8 and later).
- `license` and `compatibility` fields in the skill frontmatter.

### Changed

- The config moved out of the skill folder by default, so updating or reinstalling the skill keeps it.
- The config uses `- Label: value` lines so the script can read it, and names the resume used for fit ratings.
- Instructions name tool capabilities instead of one app's tool names.
- Gmail sender filters search by domain (`myworkday.com`, `greenhouse.io` and others) instead of words such as `linkedin`, which matched every notification.
- Resume tailoring checks `occurrencesChanged` after the replacement, and explains the regex limits (RE2 syntax, single paragraph).

## [0.1.0] - 2026-12-10

### Added

- First version of the skill: WhatsApp sweep, tracker rows, resume tailoring and Gmail status check.

[1.0.0]: https://github.com/gkumar2702/job-search-tracker-skill/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/gkumar2702/job-search-tracker-skill/releases/tag/v0.1.0
