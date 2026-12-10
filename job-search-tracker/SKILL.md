---
name: job-search-tracker
description: A job-search workflow. Find job roles (links saved in your WhatsApp self chat, LinkedIn, links pasted in chat), check whether each is still open and in your preferred location, add them to a Google Sheet tracker as To Apply, tailor a resume Google Doc for each role, and check Gmail for application status (confirmations, assessments, interviews, rejections) and update the sheet. Use this whenever the user mentions job links, job roles, a "to apply" list, the job tracker, applications, tailoring a resume for a JD, recruiter emails, or asks "any updates on my applications", "check my whatsapp self messages", "check gmail for status", even if they don't name the tracker.
---

# Job search tracker

This skill covers four recurring jobs in a job search:

| Request sounds like | Do | Read first |
|---|---|---|
| "check my whatsapp self messages", "sweep my saved jobs" | Find new job links in the WhatsApp self chat, check each one, add the open ones in the preferred location to the tracker | `references/whatsapp-sweep.md`, then `references/tracker.md` |
| A job link or pasted JD, "add this to the tracker" | Read the JD, add a tracker row | `references/tracker.md` |
| "tailor my resume for this role" | Copy the closest resume Google Doc, rewrite the summary, check the PDF | `references/resume-tailoring.md` |
| "check gmail for status", "any updates on my applications" | Search Gmail for job emails since the last check, update Status, Next Step and Follow-up in the tracker | `references/gmail-status.md` |

Several of these often run together ("check whatsapp and add to the to apply list", "add it and tailor a resume"). Do them in the order of the table.

## Before you start

1. Read `config.md` in this skill's folder. It holds the user's tracker sheet ID, resume doc IDs, email addresses, preferred location, WhatsApp chat name, and what they may and may not claim on a resume. If `config.md` is missing, copy `config.example.md` to `config.md` and ask the user to fill in the blanks before doing anything that writes.
2. If you keep notes or memory between sessions, read them for current state: tracker rows added since the config was written, the last WhatsApp sweep cutoff, the last Gmail check date. Current state from notes beats the config.
3. Load the tools you need in one search: Google Sheets (`get_values`, `update_values`), Google Drive (`copy_file`, `read_file_content`, `download_file_content`), Google Docs (`update_doc`), Gmail (`search_threads`, `get_thread`), and a browser tool (for WhatsApp Web and job pages).

## Rules

- **Location filter.** Skip roles outside the preferred locations in `config.md`. Flag, don't silently delete, any row already in the tracker that is outside them.
- **Stay factual.** Resume text and fit notes may only claim what is in the "may claim" list in `config.md`. When unsure whether the user has used a tool or worked in a domain, ask.
- **Google Sheets** for any table the user asks for, unless they name another format.
- **Reminders and calendar.** Deadlines and follow-ups go to the reminder app named in `config.md`; time-blocked sessions (prep, tests, interviews) go on the calendar. Check for an existing reminder or event before adding one.
- **No JavaScript on WhatsApp Web.** Read it with page text and scrolling only. JavaScript is fine on LinkedIn and company career sites.
- **Don't apply, submit forms, send emails or reply to recruiters** without the user's go-ahead in chat. Draft replies in Gmail if asked; the user sends them.
- **Paste-ready text** (summaries, form answers) goes in plain code blocks, because copying formatted text can add stray characters.

## Fit rating

When adding a role, rate fit against the user's most general resume (named in `config.md`) as High, Medium-High, Medium, Medium-Low or Low, and write "Matches: ... Gaps: ..." in Notes. Use the JD's must-haves: years of experience, degree, named tools, domain. Common gaps to check: postgraduate degree required, deep-learning frameworks, Kubernetes, causal inference, recommender systems, SAP, more years than the user has, people-manager experience. Say plainly when the level is below the user's, since pay may be lower.

## Finishing

1. Re-read the rows you wrote with `get_values` and check company, role and status landed in the right columns.
2. Close any browser tabs you opened. Leave WhatsApp open if it was open before.
3. Save the new state to your notes, if you keep them: new rows and their numbers, the new sweep cutoff, the last Gmail check date, any new rule the user gave.
4. Reply with: what was added or changed (a short table: row, company and role, fit, main point), what was skipped and why, anything that needs the user's decision (end with that question on its own line), and a link to the tracker.
