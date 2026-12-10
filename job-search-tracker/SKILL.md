---
name: job-search-tracker
description: A job-search workflow. Find job roles (links saved in a WhatsApp self chat, LinkedIn, links pasted in chat), check whether each is still open and in the preferred location, add them to a Google Sheet tracker as To Apply, tailor a resume Google Doc for each role, and check Gmail for application status (confirmations, assessments, interviews, rejections) and update the sheet. Use this whenever the user mentions job links, job roles, a "to apply" list, the job tracker, applications, tailoring a resume for a job description, recruiter emails, or asks "any updates on my applications", "check my whatsapp self messages", "check gmail for status", even if they don't name the tracker.
license: MIT
compatibility: Needs Google Sheets, Google Drive, Google Docs and Gmail connectors. The WhatsApp sweep and job-page reading need a browser tool such as Claude in Chrome. Scripts need Python 3.9 or later.
---

# Job search tracker

This skill covers four recurring tasks in a job search:

| Request sounds like | Do | Read first |
|---|---|---|
| "check my whatsapp self messages", "sweep my saved jobs" | Find new job links in the WhatsApp self chat, check each one, add the open ones in the preferred location to the tracker | `references/whatsapp-sweep.md`, then `references/tracker.md` |
| A job link or pasted job description, "add this to the tracker" | Read the job page, add a tracker row | `references/tracker.md` |
| "tailor my resume for this role" | Copy the closest resume Google Doc, rewrite the summary, check the PDF | `references/resume-tailoring.md` |
| "check gmail for status", "any updates on my applications" | Search Gmail for job emails since the last check, update Status, Next Step and Follow-up in the tracker | `references/gmail-status.md` |

Several of these often run together ("check whatsapp and add to the to apply list", "add it and tailor a resume"). Do them in the order of the table.

## Before you start

1. **Load the config.** Run `python3 scripts/check_config.py` from this skill's folder. It finds the config in this order: the path in `$JOB_SEARCH_CONFIG`, then `~/.config/job-search-tracker/config.md`, then `config.md` in this folder. It prints the config path and any fields still unfilled, and exits non-zero if a required field is missing. If it fails, show the user what is missing and ask them to fill it in, starting from `config.example.md`, before doing anything that writes. If you can't run scripts, read the config file directly.
2. **Load current state.** If you keep notes or memory between sessions, read them for state the config doesn't hold: rows added since, the last WhatsApp sweep cutoff, the last Gmail check date. Notes are more recent than the config.
3. **Load tools by capability.** Connector tool names differ between apps. Find the tools for: reading and writing sheet values; copying, reading and exporting Drive files; batch-updating a Google Doc; searching and reading Gmail threads; and, for WhatsApp and job pages, opening a browser tab, reading page text, scrolling and taking screenshots. If your app loads tools on demand, load all of them in one search.

## Rules

- **Location filter.** Skip roles outside the preferred locations in the config. If a row already in the tracker is outside them, flag it to the user; don't delete it on your own.
- **Stay factual.** Resume text and fit notes may only claim what is in the config's "may claim" list. If you're not sure the user has used a tool or worked in a domain, ask.
- **Google Sheets** for any table the user asks for, unless they name another format.
- **Reminders and calendar.** Deadlines and follow-ups go to the reminder app named in the config. Time-blocked sessions (prep, tests, interviews) go on the calendar. Check for an existing reminder or event before adding one.
- **No JavaScript on WhatsApp Web.** Read it with page text, scrolling and screenshots only. On job sites, read only the pages the user saved or asked about; don't crawl search results in bulk.
- **The user acts; you prepare.** Don't apply, submit forms, send emails or reply to recruiters unless the user says so in chat. Draft replies in Gmail if asked; the user sends them.
- **Paste-ready text** (summaries, form answers) goes in plain code blocks, because copying formatted text can add stray characters.

## Fit rating

When adding a role, rate fit against the resume the config marks as most general. Use one of: High, Medium-High, Medium, Medium-Low, Low. Write "Matches: ... Gaps: ..." in Notes, based on the job's must-haves: years of experience, degree, named tools, domain. Gaps worth checking every time:

- a postgraduate degree required
- deep-learning frameworks, Kubernetes, causal inference or recommender systems
- SAP or other enterprise platforms
- more years than the user has, or experience managing managers

If the level is below the user's, say so plainly, since pay may be lower.

## Finishing

1. Re-read the rows you wrote and check that company, role and status landed in the right columns.
2. Close any browser tabs you opened. Leave WhatsApp open if it was open before.
3. Save the new state to your notes, if you keep them: new rows and their numbers, the new sweep cutoff, the last Gmail check date, any new rule the user gave.
4. Reply with:
   - what was added or changed, as a short table (row, company and role, fit, main point)
   - what was skipped and why
   - a link to the tracker
   - anything that needs the user's decision, as a question on its own line at the end
