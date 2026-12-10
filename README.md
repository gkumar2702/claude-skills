# job-search-tracker

A Claude skill for running a job search from one place:

1. **Find roles**: read job links saved in your WhatsApp self chat (or pasted in chat), check whether each is still open and in your preferred location.
2. **Track them**: add each role to a Google Sheet with its requirements, a fit rating, matches and gaps, and status `To Apply`.
3. **Tailor resumes**: copy the closest resume Google Doc, rewrite the summary for the job description using only facts you have listed, and check the PDF layout.
4. **Check status**: search Gmail for confirmations, assessments, interview invites and rejections since the last check, update each row's status and next step, and add reminders for deadlines.

It never applies, submits forms or emails recruiters on its own. It drafts; you send.

## Requirements

- Claude Code (or another Claude app that supports skills)
- Connectors: Google Sheets, Google Drive, Google Docs, Gmail
- A browser tool for WhatsApp Web and job pages (for example Claude in Chrome)

## Install

```bash
git clone https://github.com/gkumar2702/job-search-tracker-skill.git
cp -r job-search-tracker-skill/job-search-tracker ~/.claude/skills/
cp ~/.claude/skills/job-search-tracker/config.example.md ~/.claude/skills/job-search-tracker/config.md
```

Then fill in `config.md`: your tracker sheet ID, resume doc IDs, email addresses, preferred location, and the lists of what you may and may not claim on a resume. `config.md` is git-ignored.

### Tracker sheet

Create a Google Sheet with a tab named `Applications` and these headers in row 1 (columns A to S):

```
Date Added, Company, Role, Team, Location, Job ID, Job Link, Seniority, Min Experience, Must-Have Qualifications, Preferred Qualifications, Key Responsibilities, Status, Applied On, Resume Used, Referral / Contact, Next Step, Follow-up Date, Notes
```

Add a dropdown on Status with: To Apply, Applied, Referred, Screening, Interviewing, Offer, Rejected, Withdrawn, On Hold.

## Use

Ask in plain words, for example:

- "check my whatsapp self messages and add new jobs to the to apply list"
- "add this to my tracker: https://www.linkedin.com/jobs/view/1234567890/"
- "tailor my resume for this role"
- "check gmail for status on my applications"

## Files

```
job-search-tracker/
├── SKILL.md                 # workflow, rules, fit rating, how to finish
├── config.example.md        # template for your IDs and resume facts
└── references/
    ├── tracker.md           # sheet columns, adding rows, reading job pages
    ├── whatsapp-sweep.md    # reading the self chat
    ├── resume-tailoring.md  # copy, rewrite summary, check PDF
    └── gmail-status.md      # search queries, status mapping, report
```

## License

MIT
