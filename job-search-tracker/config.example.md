# Job search config

Copy this file to `~/.config/job-search-tracker/config.md` and fill in every `<...>` value. That location survives reinstalling or updating the skill. You can also point `$JOB_SEARCH_CONFIG` at another path, or put `config.md` next to `SKILL.md` (it is git-ignored there).

Check it with:

```bash
python3 scripts/check_config.py
```

Keep the `- Label: value` format: the script reads values by their labels.

## Tracker

- Tracker sheet ID: `<TRACKER_SHEET_ID>`
- Tracker tab: `Applications`
- Sweep report sheet ID (optional): `<SWEEP_SHEET_ID>`

The sheet ID is the long string in the sheet's URL, between `/d/` and `/edit`.

## You

- WhatsApp self chat name: `<Your Name> (You)`
- Gmail addresses: `<you@gmail.com>`
- Preferred locations: `<City>`
- Years of experience: `<N>`
- Current title and employer: `<Title, Employer>`
- Reminder app: `<Apple Reminders, list "Job Search">`
- Calendar: `<Google Calendar>`
- Study notes folder (optional): `<path>`

List every address job emails arrive at, comma-separated. Gmail ignores dots, so `y.o.u@gmail.com` and `you@gmail.com` reach the same inbox; list both if employers use both.

## Resume docs

Google Docs you can edit, one per role type. The skill copies the closest one for each new role. Delete rows you don't need; keep at least one.

| Role type | Doc ID |
|---|---|
| ML-heavy data scientist | `<DOC_ID>` |
| Product, payments or risk analytics | `<DOC_ID>` |
| BI or analytics engineering | `<DOC_ID>` |
| AI or LLM | `<DOC_ID>` |
| Data engineering | `<DOC_ID>` |

- Most general resume (used for fit ratings): `<role type from the table>`
- Summary limit: `<8 lines, 570-620 characters>`

## What you may claim

Tools, domains, numbers and projects you can back up in an interview. The skill uses only these.

- `<Python, SQL, Spark, Airflow, BigQuery, Tableau>`
- `<A/B tests on X>`
- `<forecasting model in production that saved $Y>`
- `<led a team of N>`

## Never claim unless you confirm

- `<Databricks, Kubernetes, causal inference, recommender systems>`

## Job discovery

Optional. Used when you ask the skill to search for new roles.

- Target titles: `<Senior Data Scientist, Lead Data Analyst, Analytics Manager>`
- Minimum fit to add: `<Medium-High>`
- Job boards file (optional): `<~/.config/job-search-tracker/job-boards.txt>`

Start the boards file from `assets/job-boards.example.txt` in the skill folder.

## Standing preferences

Optional. Anything the skill should always or never do for you, for example:

- `<leave known typos in the resume as they are>`
- `<Workday fields reject some characters; write 1.2M USD instead of $1.2M there>`
- `<recruiter-form answers (notice period, expected pay): confirm before reuse>`
