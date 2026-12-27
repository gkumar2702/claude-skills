# claude-skills

[![CI](https://github.com/gkumar2702/claude-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/gkumar2702/claude-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Claude skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview), one folder each:

| Skill | What it does |
|---|---|
| [`job-search-tracker`](#job-search-tracker) | Finds job roles, tracks them in a Google Sheet, tailors resume Google Docs and checks Gmail for application status. |
| [`talk-less`](#talk-less) | Switches a session into a low-token mode when you are close to a usage limit. |
| [`full-power`](#full-power) | Runs one large task with parallel agents and independent checks when you have usage to spare. |
| [`youtube-uploader`](#youtube-uploader) | Uploads videos to your YouTube channel with title, description, tags, subtitles and thumbnail, then checks and publishes them. |

Install a skill in Claude Code by copying its folder into `~/.claude/skills/`, or run `make package` and upload `dist/<skill>.skill` in a Claude app. `youtube-uploader` works only in Claude Code, because it needs your video files and a browser sign-in on your computer.

## job-search-tracker

A skill that runs the repetitive parts of a job search, using your Google Sheets, Docs, Drive and Gmail:

| Task | What happens |
|---|---|
| **Find roles** | Reads job links you saved in your WhatsApp self chat (or pasted in chat), opens each one, and checks that it is still open and in your preferred location. |
| **Search for roles** | On request, searches LinkedIn, a regional portal such as Naukri, and companies' public job boards (Greenhouse, Lever, Ashby, SmartRecruiters) for open roles in your locations, rates each against your resume, and adds only those at or above the fit you ask for. |
| **Track them** | Adds each role to a Google Sheet with its requirements, a fit rating, matches, gaps and the status `To Apply`. Skips duplicates. |
| **Tailor resumes** | Copies the closest resume Google Doc, rewrites the summary for the job using only facts you listed, and checks the exported PDF layout. |
| **Check status** | Searches Gmail for confirmations, assessments, interview invites and rejections since the last check, updates each row, and adds reminders for deadlines. |

### What it will not do

The skill prepares; you act. It does not apply to jobs, submit forms, send emails or reply to recruiters unless you tell it to in the chat. Resume text and fit notes use only the facts you list in your config, so it can't invent experience.

### Requirements

- Claude Code, or another Claude app with skills enabled
- Connectors: Google Sheets, Google Drive, Google Docs and Gmail
- A browser tool for WhatsApp Web, job pages and portal searches, such as Claude in Chrome (only for finding and searching roles)
- Python 3.9 or later for the helper scripts, with internet access for `search_job_boards.py`

### Install

#### Claude Code

```bash
git clone https://github.com/gkumar2702/claude-skills.git
cp -r claude-skills/job-search-tracker ~/.claude/skills/
```

To update later, pull and copy again. Your config lives outside the skill folder, so updating doesn't touch it.

#### Claude apps (upload)

```bash
make package          # writes one dist/<skill>.skill file per skill
```

Upload the `.skill` file where your app manages skills. If your app runs skill scripts in a sandbox without internet access, `search_job_boards.py` can't reach the job boards; the browser-based searches still work. An uploaded skill can't read files on your computer, so for this route build a private package that includes your config: put your `config.md` next to `SKILL.md`, run `python3 tools/package_skill.py --include-config`, and don't share that file.

### Configure

1. Create your config from the template:

   ```bash
   mkdir -p ~/.config/job-search-tracker
   cp ~/.claude/skills/job-search-tracker/config.example.md ~/.config/job-search-tracker/config.md
   ```

2. Fill in every `<...>` value: tracker sheet ID, Gmail addresses, preferred locations, resume doc IDs, and the lists of what you may and may not claim on a resume.
3. Check it:

   ```bash
   python3 ~/.claude/skills/job-search-tracker/scripts/check_config.py
   ```

   It lists anything still unfilled and exits non-zero until the required fields are set. To keep the config somewhere else, set `JOB_SEARCH_CONFIG` to its path.

#### Tracker sheet

Create a blank Google Sheet and import [`job-search-tracker/assets/tracker-template.csv`](job-search-tracker/assets/tracker-template.csv) (File > Import > Replace current sheet). Rename the tab to `Applications`, or to the tab name in your config. Then add a dropdown on the Status column (M) with these values: To Apply, Applied, Referred, Screening, Interviewing, Offer, Rejected, Withdrawn, On Hold.

### Use

Ask in plain words, for example:

- "check my whatsapp self messages and add new jobs to the to apply list"
- "find 12 open roles that are a high or medium-high match for me"
- "add this to my tracker: https://www.linkedin.com/jobs/view/1234567890/"
- "tailor my resume for the Acme data scientist role"
- "any updates on my applications? check gmail"

The skill reads the config, does the work, re-reads what it wrote, and replies with a short table of changes, what it skipped and why, and any decision it needs from you.

### Privacy

Your sheet and doc IDs, email addresses and resume facts stay in your config, which is outside the repo or git-ignored. The skill reads your Gmail and WhatsApp only when you ask, and only through the connectors and browser you have authorized.

### Limitations

- Reading WhatsApp Web depends on its page layout and on how much history it has loaded; very old messages may need the phone.
- Some career sites render job descriptions in ways page-text tools can't read; the skill then falls back to screenshots or records "JD not captured".
- The summary line count from `summary_fit.py` is an estimate. The PDF export is the real check.
- Searching depends on each site allowing automated reads. Workday career sites and some portals block it; the skill skips those and says so. It never solves CAPTCHAs or logs in for you.
- Company job-board slugs change when companies switch providers. The script reports boards that fail so you can prune your list.

## talk-less

A small skill for when you are close to a usage or token limit. It switches the rest of the session into a low-budget mode: replies carry only the work (no preamble, recap, praise, apologies or Markdown formatting), and tool use stays small (searches before reads, line ranges instead of whole files, trimmed command output, no re-reading unchanged files, no subagents). In an agentic session most usage comes from context that is re-sent every turn, so the tool-use rules save more than the reply rules.

It starts when you run `/talk-less` or say something like "10% left", "about to hit my limit" or "save tokens". A one-off "keep it short" does not start it. Say "back to normal" to end it. Brevity never overrides safety: it still asks before destructive actions and still reports failures.

Install it the same way as the main skill:

```bash
cp -r claude-skills/talk-less ~/.claude/skills/
```

or upload `dist/talk-less.skill` after `make package`.

It is adapted from a prompt shown in an Instagram reel; [`talk-less/SKILL.md`](talk-less/SKILL.md) keeps the original text and notes what changed.

## full-power

The opposite of `talk-less`: a mode for finishing one large task when you have more usage than normal. It splits the work across parallel agents (one per independent part, up to 4 at once), has a different agent check each result, and keeps going without asking whether to continue.

Run `/full-power <task>`, or say something like "use as many agents as you need" or "use my 2x limit on this". Without a task, it suggests up to three and waits for you to choose. It stops when the task is finished, even if usage is left.

- **Approval:** the skill tells Claude not to send, submit, commit, push, publish, pay for or delete anything without your approval. Claude prepares those actions and asks for them together at the end. These are instructions, not a technical block, so keep your permission settings on.
- **Resuming:** progress notes go to `~/full-power-notes/` unless you name another place, so a new session can continue after a usage reset. Delete old notes when you no longer need them.
- **Your computer:** it runs at most 2 heavy processes at once, or 1 on a machine with 8 GB of memory or less.

Parallel agents use your limit much faster than a single conversation, so it is a poor fit for small tasks. It works best in Claude Code; in an app without agents, it does the parts one after another.

```bash
cp -r claude-skills/full-power ~/.claude/skills/
```

or upload `dist/full-power.skill` after `make package`.

It is adapted from a joke prompt in an Instagram reel; [`full-power/SKILL.md`](full-power/SKILL.md) notes what was kept and changed.

## youtube-uploader

Uploads video files from your computer to your own YouTube channel through the official YouTube Data API. Claude runs one Python script that does the work.

| Task | What happens |
|---|---|
| **Check** | Checks titles, descriptions, tags, chapters, subtitles and thumbnails against YouTube's limits before anything is sent. |
| **Upload** | Uploads each video as private, with its subtitles and thumbnail. An interrupted upload continues where it stopped. |
| **Verify** | Compares the title, description, tags, length, subtitles and thumbnail on YouTube with your files. |
| **Publish** | Changes a video to unlisted, public or private. |
| **Correct** | Shows the difference, then replaces the title, description and tags of an uploaded video. |
| **Playlist and links** | Adds the videos to a playlist in order, and lists their addresses. |

### What it will not do

It does not delete videos or change videos outside your project file. A changing command only prints its plan unless it has `--yes`, and the skill tells Claude to add `--yes` only after you agree. Approval to upload is not approval to publish. These are instructions, not a technical block; [`setup.md`](youtube-uploader/references/setup.md) has permission rules that make Claude Code ask you each time.

You decide the three statements made to YouTube in your name: made for kids, realistic AI content and paid promotion.

### Requirements

- Claude Code on macOS or Linux
- Python 3.9 or later, and `ffprobe` (part of ffmpeg)
- A YouTube channel, and your own Google Cloud project with the YouTube Data API enabled

### Install

```bash
cp -r claude-skills/youtube-uploader ~/.claude/skills/
```

Then follow [`setup.md`](youtube-uploader/references/setup.md) once to create your Google key and sign in. While your Google project is in test mode, you have to sign in again every 7 days.

### Use

- "upload talk.mp4 to my YouTube channel"
- "check the videos in my course project before we upload them"
- "make video 1 public"
- "fix the typo in the description of video 2"

### Privacy

Your Google key, sign-in and upload progress stay in `~/.config/youtube-uploader`, outside this repo. The script sends the sign-in only to Google. Don't share `client.json` or `token.json`. `logout` withdraws the access. Use of the API is subject to the [YouTube Terms of Service](https://www.youtube.com/t/terms) and the [Google Privacy Policy](https://policies.google.com/privacy).

### Limitations

- YouTube limits how many videos a channel can upload in a day, and the API has a daily quota.
- A video file can't be replaced at the same address. Upload it again as a new video.
- The subtitles are one `.srt` file per video, in the language of the project.
- Changed subtitles or thumbnails are reported, not sent again. Replace them in YouTube Studio, then tell Claude.
- It stops if the channel already has a video with the same title.
- Check the AI content and paid promotion statements in YouTube Studio; the script does not compare them.

## Repository layout

```text
job-search-tracker/            the skill (this folder is what gets installed)
├── SKILL.md                   workflow, rules, fit rating, how to finish
├── config.example.md          template for your IDs and resume facts
├── assets/
│   ├── tracker-template.csv   header row for a new tracker sheet
│   └── job-boards.example.txt starter list of company job boards
├── references/
│   ├── job-discovery.md       searching portals and job boards, screening, fit
│   ├── tracker.md             sheet columns, adding rows, reading job pages
│   ├── whatsapp-sweep.md      reading the self chat
│   ├── resume-tailoring.md    copy, rewrite the summary, check the PDF
│   └── gmail-status.md        search queries, status mapping, report
└── scripts/
    ├── check_config.py        finds the config and reports unfilled fields
    ├── summary_fit.py         checks a summary against a character and line limit
    └── search_job_boards.py   lists roles from public job-board APIs by title and location
talk-less/
└── SKILL.md                   low-budget mode rules (no scripts)
full-power/
└── SKILL.md                   high-budget mode rules (no scripts)
youtube-uploader/
├── SKILL.md                   commands, approval rules, steps, what to do on errors
├── assets/
│   ├── project.example.json   template for a project: list of videos and settings
│   └── video.example.md       template for title, description and tags
├── references/
│   └── setup.md               requirements, Google key, sign-in, permission rules, limits
└── scripts/
    ├── youtube_upload.py      the commands; the only script to run
    ├── google_client.py       sign-in, requests, resumable upload
    └── video_files.py         project files and offline checks
tools/
├── validate_skill.py          format, file-reference and privacy checks for every skill folder
└── package_skill.py           builds dist/<skill>.skill for every skill folder
tests/                         unit tests for scripts and tools
```

## Development

```bash
make check      # validate + unit tests + package, the same as CI
```

`tools/validate_skill.py` treats every top-level folder with a `SKILL.md` as a skill. It checks each skill's frontmatter against the skill format limits, that every file the docs mention exists, and that no personal data (email addresses, Google file IDs, phone numbers, Google keys, home folders with a user name, a committed `config.md`) is in the repo. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
