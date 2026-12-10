# Tailoring a resume

Each tailored resume is a Google Doc copied from an earlier one. If your original resume is a .docx you can only view, convert it to a Google Doc once and use the copies from then on. The doc IDs for each role type are in `config.md`.

## Steps

1. Pick the starting doc from the table in `config.md` by role type. Read it with Drive `read_file_content` (`includeComments: true`) to get the current summary text.
2. `copy_file` it with title `<Name>_Resume<Year>_<Company>_<Role>` (no spaces in the role part, e.g. `Acme_SeniorDataScientist`).
3. Write the new summary for the JD's must-haves, using only facts from the "may claim" list in `config.md`. Keep it within the layout limit in `config.md`. Count characters with a script before writing; a summary one line too long can push a two-column layout onto an extra page.
4. Replace it with one `update_doc` batch of `replaceAllText` requests. For the summary use `searchByRegex: true` and `matchCase: true`, matching from the old summary's first words to its last words with `.*?` in between. Escape `+`, `$`, `.` and parentheses. Small extra edits can go in the same batch, for example one line in a skills list.
5. Export with `download_file_content` and `exportMimeType: application/pdf`, then read the PDF. Check the summary's line count, that the page count matches the starting doc, and that nothing moved onto a blank page.
6. Save the PDF to the user's Downloads folder as `<doc title>.pdf`.
7. Put the doc link in the tracker's Resume Used column (O). Record the new doc ID in your notes.
8. Reply with the new summary in a plain code block, the other edits, matches and gaps.

## Factual limits

- Claim only what is in the "may claim" list in `config.md`. Never add anything from the "never claim" list unless the user confirms it in chat, then add it to the config.
- Don't change the job title or dates on the resume; flag mismatches with job portals instead.
- Follow the standing preferences in `config.md` (known typos to leave, characters a portal rejects).
