# Finding new roles

Goal: when the user asks for new roles ("find me jobs that match", "look for more roles"), search the job portals and company job boards, keep only open roles in the preferred locations that rate at or above the fit the user asked for, and add them to the tracker as To Apply. Stop when you reach the number the user asked for. If they named no number, stop at 12. If the sources run dry before that, stop and report how many you found rather than lowering the fit bar.

This is the one task that searches job sites in bulk. Do it only when the user asks for a search.

## Before searching

Collect, from the config, your notes and the request:

- **Target titles.** Start from the user's current title and the role types in the config's resume table, then add the variants employers use. For data roles: Lead Data Analyst, Senior Data Scientist, Lead Data Scientist, Analytics Manager, Senior Product Analyst, Staff Data Analyst, Data Science Manager, Decision Scientist, Business Intelligence Manager, plus domain terms from the user's experience (payments, risk, fintech, growth).
- **Experience band.** The user's years from the config. A posting fits if its band contains those years. Postings whose band tops out 2 or more years below the user's level are usually junior; skip them unless the domain match is strong, and then flag "level below yours" in Notes.
- **Minimum fit.** High, or High and Medium-High, or whatever the user said. Don't add rows below it.
- **Exclusions.** Every company and job ID already in the tracker; roles the user chose to skip earlier (from your notes); re-apply waits from past rejections (for example, Google's assessment wait or a company's 1-year rule).

## Sources

Work through these in order and keep a running shortlist. A source that blocks automated access, or asks for a login or CAPTCHA, gets skipped and reported. Never solve a CAPTCHA, and never log in for the user. If a site needs the user's login to show listings, ask them to log in themselves, or move on.

### 1. LinkedIn job search (browser tool)

- Search URL: `https://www.linkedin.com/jobs/search/?keywords=<title>&location=<city>&f_TPR=r604800` (past week; `r1209600` for two weeks). Add `&f_E=4%2C5` for mid-senior and director levels.
- Run one search per title variant. From each results page, note title, company and job ID (the number in `/jobs/view/<id>/`, or `currentJobId=` in the URL when a card is selected).
- Go one request at a time. LinkedIn returns HTTP 429 when requests come in parallel; when that happens, wait and slow down instead of retrying at once.
- The company name on a card can be a page alias that differs from the employer. The job text says who is hiring; use that name in the tracker.

### 2. Company job boards (script)

Many companies post on Greenhouse, Lever, Ashby or SmartRecruiters, which have public JSON APIs. Run:

```bash
python3 scripts/search_job_boards.py --boards <boards file> --location "<city regex>" --details --skip-file <tracker links file>
```

- Start the boards file from `assets/job-boards.example.txt`; the config can name the user's own copy.
- `--include` and `--exclude` take title regexes; the defaults suit data and analytics roles. Change them for other fields.
- `--skip-file` takes job URLs or IDs to leave out, one per line. Paste the tracker's Job ID (F) and Job Link (G) columns into it. IDs are compared whole, and a cell such as `Greenhouse 7813411` works.
- SmartRecruiters boards are paged; the script fetches every page. A company that switched providers shows up as "skipped" on stderr; remove or fix that line in the boards file.
- With `--details`, each match carries the years phrases and a requirements excerpt, which is usually enough for a first fit check.
- Workday career sites don't allow this kind of search. Read Workday roles from their job links instead (LinkedIn usually links to them).

### 3. Regional job portals (browser tool)

Use the portal that is common in the user's country. For India, Naukri:

- Search URL: `https://www.naukri.com/<title-words>-jobs-in-<city>?experience=<years>&jobAge=7`, with words joined by hyphens.
- Each result card has the title link, company, experience band and a numeric job ID at the end of the link.
- A job page opens at `https://www.naukri.com/job-listings-x-<id>` with any slug in place of `x`. It shows posted date, applicant count and the job text.
- A note that the post is "aggregated from an external source" means the employer didn't post it on the portal. Apply on the company's own site and say so in Next Step.
- Broad titles return many IT-services and staffing roles. Product companies are easier to find through LinkedIn and the boards script.

Indeed works the same way, but results in some regions are mostly staffing roles, and it may block automated browsing.

## Reading a job

For each shortlisted role, open the job page and capture:

- whether it is open ("No longer accepting applications", "Not currently accepting", "job not available", a 404 or an expired notice all mean closed)
- location and work mode (on-site, hybrid, remote)
- the experience band, and the must-have list (from the "Minimum requirements", "Basic qualifications", "What you'll need" or "Requirements" heading)
- posted date and applicant count, if shown

On job sites (never on WhatsApp), a short JavaScript snippet that returns the text after "About the job" and the first requirements heading saves time. Cap what it returns at about 900 characters, because longer tool output gets cut off. Click "See more" or read the page text when the description is collapsed.

## Screening

Drop a role, and note why, when any of these is true:

- It is closed, or outside the preferred locations.
- Its band is well below the user's level (see Experience band above), or it needs far more years or people-management than the user has (for example, "6+ years managing managers").
- Its must-haves centre on something in the config's "never claim" list (for example, deep-learning frameworks, Kubernetes, causal inference, a specific enterprise platform), or on a domain the user has never worked in, with no overlap elsewhere.
- It is mislabelled: read the job text, not just the title. A "Manager - Data Analytics" can be a program-manager role.

Rate the rest with the fit rating in `SKILL.md`, and keep those at or above the minimum.

## Duplicates and repeat companies

- Match on company plus job ID, and on company plus a close title. A role seen on LinkedIn and Naukri is one row; prefer the company's own job link.
- When the user already applied to the same company recently, add the new role, but note the earlier row in Notes. Some companies limit how many open applications one person can have, and a referrer should know about both.

## Writing rows

Follow `references/tracker.md`. For each row:

- Status `To Apply`; Date Added today.
- Job ID: the portal's ID, prefixed with its source when it isn't the employer's own (for example `Naukri 071226501026`, `Greenhouse 7813411`).
- Notes: `Fit: <rating>. Found on <source> <date> (posted <when>, <N> applicants). Matches: ... Gaps: ...`, plus any level, repeat-company or apply-elsewhere note.
- Next Step: the resume doc to start from (the closest role type in the config) and where to apply.
- Key Responsibilities: `Not captured (only the qualifications section was read)` when that's the case.

## Report

Reply with the table described in `SKILL.md` (row, company and role, fit, main point), then:

- what you skipped, grouped by reason (level, tools, domain, closed, mislabelled)
- which sources failed or were blocked
- the tracker link
- one question on its own line, usually whether to tailor resumes for the High-fit rows first

Save to your notes: the new rows, the queries and sources that worked, and the roles you skipped, so the next search doesn't check them again.
