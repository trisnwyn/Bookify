---
description: Turn the attached source into a practice quiz, as an interactive HTML page or a printable PDF.
---

This command establishes `teachable` mode for a quiz. Questions, answers and
explanations are learning aids written from the supplied source; every
question must be answerable from that source and carry its source anchor. Use
no outside material unless the arguments explicitly request it and supply a
source to cite. Do not ask which mode to use.

$ARGUMENTS

Treat the user's composer attachments as the supplied source. Preserve the
requested language, audience, number of questions, difficulty, question types
and output path. Do not rely on `@path` expansion or pass user arguments to a
shell. If no source is attached or named, ask for it once.

Choose the output format from the request: an interactive online quiz (`html`),
a printable quiz (`pdf`) or both. If the request does not say, ask once, in one
short question, whether they want the interactive HTML quiz, the printable PDF
quiz, or both, then continue without further questions.

If the arguments explicitly request source-faithful mode, state the conflict, do
not switch modes silently, and ask for one brief resolution: keep this quiz
entry, or use `/bookify-source-faithful` for a book without teaching apparatus.

Load the Bookify skill and follow its quiz instructions. Author data files only; the engine's templates make the pages. Cover the source's
main topics in proportion, mix question types where they suit the material,
and write a short explanation for every answer. Check the quiz, build it
offline in the chosen format, inspect the PDF pages or the HTML page, fix
problems and rebuild until the quiz gate passes. Deliver the files without
asking the user to manage the build.
