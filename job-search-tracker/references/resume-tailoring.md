# Tailoring a resume

Each tailored resume is a Google Doc copied from an earlier one. If your original resume is a .docx you can only view, convert it to a Google Doc once and use the copies from then on. The doc IDs for each role type are in the config.

## Steps

1. Pick the starting doc from the config's table by role type. Read it as text through Drive to get the current summary.
2. Copy it through Drive with the title `<Name>_Resume<Year>_<Company>_<Role>` (no spaces in the role part, e.g. `Acme_SeniorDataScientist`).
3. Write the new summary for the job's must-haves, using only facts from the config's "may claim" list. Check its length before writing it:

   ```bash
   python3 scripts/summary_fit.py --max-chars 620 --max-lines 8 "<new summary>"
   ```

   Use the limits from the config. The line count is an estimate from an average line width; the PDF check in step 5 is the real test. A summary one line too long can push a two-column layout onto an extra page.
4. Replace it with one Docs batch update made only of `replaceAllText` requests. For the summary set `searchByRegex: true` and `matchCase: true`, and match from the old summary's first words to its last words with `.*?` in between. The pattern uses RE2 syntax and matches within one paragraph, so this works only when the summary is a single paragraph. Escape `+ $ . ( ) [ ] ? *` in the pattern; `replaceText` is literal and needs no escaping. Check the reply: `occurrencesChanged` must be 1 for each request. If it is 0, the pattern didn't match; re-read the doc and fix the pattern. Small extra edits can go in the same batch, for example one line in a skills list.
5. Export the doc as PDF (Drive export with MIME type `application/pdf`) and read the PDF. Check the summary's line count, that the page count matches the starting doc, and that nothing moved onto a blank page.
6. Save the PDF to the user's Downloads folder as `<doc title>.pdf`.
7. Put the doc link in the tracker's Resume Used column (O). Record the new doc ID in your notes.
8. Reply with the new summary in a plain code block, the other edits, matches and gaps.

## Factual limits

- Claim only what is in the config's "may claim" list. Add nothing from the "never claim" list unless the user confirms it in chat; then suggest they add it to the config.
- Don't change the job title or dates on the resume; flag mismatches with job portals instead.
- Follow the standing preferences in the config (known typos to leave, characters a portal rejects).
