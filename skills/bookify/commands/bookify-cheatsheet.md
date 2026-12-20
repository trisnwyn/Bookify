---
description: Condense the attached source into a compact, print-ready Bookify cheatsheet.
---

This command establishes `source-faithful` mode with the cheatsheet layout.
Do not ask which mode to use. Preserve source order, coverage and meaning.
Add no teaching apparatus and no outside material.

$ARGUMENTS

Treat the user's composer attachments as the supplied source. Preserve the
requested language, audience, page limit, citation style and output path.
Do not rely on `@path` expansion or pass user arguments to a shell.
If no source is attached or named, ask for it once.

If the arguments explicitly request teachable mode or outside enrichment,
state the conflict, do not switch modes silently, and ask for one brief resolution:
keep the source-faithful sheet or use `/bookify-teachable-textbook` with
the cheatsheet layout.

Load the Bookify skill and follow its cheatsheet instructions. Aim for one A4
page by default. Merge repeated explanations into short entries while keeping
every topic, formula, unit, condition, exception, uncertainty and source anchor.
Use compact comparison tables when useful. Keep wide material within its column.
Use `--cheatsheet` on both offline builds. Inspect every page at print size,
revise overflow and verify against the matching build report. If a page limit
cannot be met legibly, preserve coverage and disclose the extra pages.
Deliver the PDF without asking the user to manage the build.
