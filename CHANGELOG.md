# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `full-power` skill: a high-budget mode for one large task. It runs one agent per independent part, has a different agent check each result, continues without check-ins, keeps notes that a new session can resume from, limits heavy processes, and holds outward-facing or irreversible actions for approval.
- `youtube-uploader` skill: uploads videos to the user's own YouTube channel through the YouTube Data API, with title, description, tags, subtitles and thumbnail. It checks the files offline, uploads as private, continues interrupted uploads without creating a second copy, compares YouTube with the files, and changes the channel only with `--yes`. It uses the standard library plus `ffprobe`.
- `tools/validate_skill.py` also reports Google keys and home folders that contain a user name. `tools/package_skill.py` leaves out Google sign-in files.

## [1.2.0] - 2026-12-16

### Added

- `talk-less` skill: a low-budget mode for sessions near a usage limit. It cuts reply text (no preamble, recap, praise, apologies or Markdown) and context use (targeted reads, trimmed command output, no re-reading unchanged files, no subagents), resumes cut-off replies from the last complete line, and keeps safety checks.

### Changed

- `tools/validate_skill.py` validates every top-level folder that holds a `SKILL.md`, checks the README's links once, and reports each privacy problem once. Passing a folder still validates just that skill.
- `tools/package_skill.py` builds a `.skill` file for every skill, or one skill with `--skill NAME`, and exits 2 on an unknown name.
- The repo is renamed from `job-search-tracker-skill` to `claude-skills`. The README opens with a table of the skills and groups each skill's sections under its own heading. Old GitHub URLs redirect.

## [1.1.0] - 2026-12-13

### Added

- Fifth task, searching for new roles: `references/job-discovery.md` covers LinkedIn search, regional portals (Naukri as the example), company job boards, reading and screening jobs, duplicates, and the report.
- `scripts/search_job_boards.py`: lists open roles from Greenhouse, Lever, Ashby and SmartRecruiters public APIs, filtered by title and location regexes, with optional years and requirements excerpts. It fetches every SmartRecruiters page, retries HTTP 429 and 5xx (honouring Retry-After), drops duplicate postings, reports boards that fail or return an unexpected response instead of stopping, and takes a skip list of tracker IDs and links that it matches whole (so `11` never hides job `112`).
- `assets/job-boards.example.txt`: starter list of company boards that returned postings.
- Optional config fields under "Job discovery": target titles, minimum fit, boards file. `check_config.py` warns when the minimum fit isn't a known rating or the boards file doesn't exist.

### Changed

- The job-site rule now allows a bulk search when the user asks for one, one request at a time. On a CAPTCHA the skill skips the site; on a login wall it asks the user to log in themselves or skips it.
- README and the skill's compatibility note say the job-board script needs internet access, which some app sandboxes don't allow.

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

[1.2.0]: https://github.com/gkumar2702/claude-skills/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/gkumar2702/claude-skills/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/gkumar2702/claude-skills/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/gkumar2702/claude-skills/releases/tag/v0.1.0
