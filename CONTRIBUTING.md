# Contributing

Issues and pull requests are welcome.

## Before opening a pull request

```bash
make check
```

This runs the same steps as CI: the skill validator, the unit tests and packaging. Python 3.9 or later; no third-party packages.

## Guidelines

- **Keep personal data out.** Use placeholders such as `<TRACKER_SHEET_ID>` and `you@gmail.com`. The validator fails on real-looking email addresses, Google file IDs and phone numbers.
- **Keep `SKILL.md` short.** It is loaded every time the skill runs. Put task detail in `references/`, and say in `SKILL.md` when to read each file.
- **Explain why.** An instruction that gives its reason is followed better than a bare rule.
- **Name capabilities, not tool names.** Connector tool names differ between Claude apps; describe what the tool does ("read sheet values"), and give exact names only as examples.
- **Scripts use the standard library only** and come with tests in `tests/`.
- **Update `CHANGELOG.md`** under an "Unreleased" heading.
- Write plain, direct prose.
