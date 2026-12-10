# Checking Gmail for application status

Goal: find every job-related email since the last check, match each one to a tracker row, update the row, and tell the user what changed and what needs action.

## Search

- Job emails may arrive at more than one address (Gmail ignores dots, so a dotless alias lands in the same inbox). The addresses are in the config.
- Start from the last check date in your notes. If there is none, go back 14 days.
- Run a few searches rather than one huge query. Gmail search syntax:
  - `after:YYYY/MM/DD -in:sent (application OR applied OR "thank you for applying" OR "next steps" OR interview OR assessment OR HackerRank OR "unfortunately" OR "not moving forward" OR offer)`
  - `after:YYYY/MM/DD -in:sent (<company 1> OR <company 2> ...)` using the companies in the tracker with status Applied, Screening or Interviewing
  - `after:YYYY/MM/DD -in:sent from:(myworkday.com OR smartrecruiters.com OR greenhouse.io OR lever.co OR avature.net OR ashbyhq.com OR jobs-noreply@linkedin.com)`

  Searching by domain keeps out the other notifications these services send. LinkedIn sends job alerts from a different address, so `jobs-noreply@linkedin.com` returns mostly application updates.
- Ignore job-alert digests and marketing. Open the full thread when the snippet doesn't make the outcome clear.

## Classify and update

| Email says | Status (col M) | Also |
|---|---|---|
| Application received / thank you for applying | Applied (if it was To Apply, set N = email date) | Note "confirmation email received <date>" |
| Online assessment, coding test, video interview invite | Screening | Q = the test and its deadline; R = deadline; add a reminder for the deadline |
| Recruiter wants a call or asks for pay, notice period or resume | Screening | P = recruiter name; Q = what they asked for; offer to draft a reply |
| Interview scheduled (round, date, time, place) | Interviewing | Q = round and time; add a calendar event if there isn't one |
| Rejection | Rejected | Note the date and any stated reason or re-apply wait |
| Offer or verbal number | Offer only for a written offer; a verbal number stays Screening or Interviewing | Note the figure |
| Nothing new for an Applied row past its follow-up date | No change | List it under "no reply yet" |

- Append to Notes (col S) with the date; don't overwrite earlier notes.
- Standard recruiter-form answers, if the config lists them, need the user's confirmation before reuse, since they may have changed.
- Never send a reply. Draft only, and only when the user asks.

## Report

Group the reply as: needs action now (tests, interviews, recruiter questions, deadlines first), status changes (row, company, old status to new), rejections, and no reply yet past follow-up. Then save the check date to your notes.
