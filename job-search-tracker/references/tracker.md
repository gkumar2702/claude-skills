# Job tracker sheet

The sheet ID and tab name are in the config. Row 1 is the header.

To create a new tracker, import `assets/tracker-template.csv` into a blank Google Sheet (File > Import), rename the tab to match the config, then add a dropdown on the Status column with the values listed below. Set up banding, a filter and the dropdown once over rows 2 to 1000, so new rows need no formatting.

## Columns (A to S)

| Col | Field | How to fill |
|---|---|---|
| A | Date Added | `YYYY-MM-DD`, today |
| B | Company | |
| C | Role | Title as posted |
| D | Team | If stated |
| E | Location | City plus hybrid/on-site, e.g. `Pune (hybrid)` |
| F | Job ID | LinkedIn job ID or the company's req ID |
| G | Job Link | Direct job page, not a search URL |
| H | Seniority | e.g. Lead, Senior, AVP, Senior IC |
| I | Min Experience | As written, e.g. `7+ years` |
| J | Must-Have Qualifications | Semicolon-separated, short |
| K | Preferred Qualifications | Semicolon-separated, or blank |
| L | Key Responsibilities | Or `Not captured (only the qualifications section was read)` |
| M | Status | One of: To Apply, Applied, Referred, Screening, Interviewing, Offer, Rejected, Withdrawn, On Hold |
| N | Applied On | `YYYY-MM-DD` once applied |
| O | Resume Used | Link to the tailored Google Doc |
| P | Referral / Contact | Recruiter or referrer name and channel |
| Q | Next Step | One concrete action, e.g. `Tailor resume and apply` |
| R | Follow-up Date | `YYYY-MM-DD` |
| S | Notes | `Fit: <rating>. Saved in WhatsApp self chat <date>. Matches: ... Gaps: ...` |

## Adding rows

1. Read the sheet first (for example `Applications!A1:S500`, or at least columns B, C, F and M) to find the first empty row and to catch duplicates. Match on company plus job ID, and on company plus a close title. Another session may have added rows since your notes were written, so don't trust a remembered row number.
2. Skip a role if it is closed, outside the preferred locations, or already in the sheet. Report each skip with the reason.
3. Write each row with `update_values` on an explicit range (e.g. `Applications!A33:S37`). Writing all new rows in one call is fine.
4. To remove a row the user asks to remove, write empty strings across A:S. Fill the gap with the next new row rather than leaving it empty.
5. When the user confirms they applied (often a portal screenshot), set M = Applied, N = the date, Q = the next step, R = a follow-up about 2 weeks out.

## Reading a job page

- **LinkedIn** (`https://www.linkedin.com/jobs/view/<id>/`): open in a new browser tab. Page text works; a short JavaScript extractor is faster. Have it return the title, whether the page says "No longer accepting applications" or "Not currently accepting applications", years required, and about 600 characters after the qualifications heading. Keep each result under about 980 characters or it may be cut off. Never run two browser batches on the same tab at once; a batch that lost its connection can keep running and mix pages.
- **Company career sites** (SmartRecruiters, Workday, Avature and others): try page text first. Some sites (for example Myntra) return little text that way; scroll and read zoomed screenshots instead. Links to an `/application/` page often lead to a login screen; open the job page instead.
- **amazon.jobs** redirects to atoz.amazon; "job not available" means closed.
- If a page can't be read after 2 or 3 tries, add the row with what you have and note "JD not captured".
