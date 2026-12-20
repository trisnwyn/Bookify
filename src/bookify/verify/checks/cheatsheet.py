"""Verify continuous reference pages without book front matter or chapter breaks."""

import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

from bookify import pdf_measure
from bookify.manuscript import model
from bookify.publish import normalize
from bookify.verify.checks import Check, failed, passed, text


def _stream(value: str) -> str:
    return re.sub(r"[\s\u00ad\u200b]", "", unicodedata.normalize("NFKC", value))


def _words(value: str) -> list[str]:
    value = re.sub(r"\u00ad\s*", "", unicodedata.normalize("NFKC", value))
    return re.findall(r"\w+", value)


def check(pdf: Path, manuscript: model.Manuscript) -> Check:
    # Physical-layout extraction interleaves the columns mid-sentence.
    raw = subprocess.run(["pdftotext", "-raw", str(pdf), "-"], capture_output=True, check=True)
    # Strip only the running footer at a page boundary so split paragraphs join.
    title = _stream(manuscript.data["metadata"]["title"])
    rendered = "".join(
        re.sub(re.escape(title) + r"\d+$", "", _stream(page))
        for page in raw.stdout.decode().split("\f")
    )
    probes = text.expected_probes(manuscript) + text.machine_read_probes(manuscript)
    paths = {
        item["id"]: "unused.svg"
        for section in manuscript.sections for item in section["blocks"] if item["type"] == "chart"
    }
    document = normalize.build(manuscript, paths, draft=True).data
    # Cells can wrap across repeated headers or be interleaved with other
    # columns. Check word counts instead of requiring contiguous cell text.
    table_words: Counter[str] = Counter()
    for section in document["sections"]:
        probes.append(section["heading"])
        for item in section["blocks"]:
            if item["type"] == "table":
                for row in [item["header"], *item["rows"]]:
                    for cell in row:
                        table_words.update(_words(cell))
            if item["type"] == "definition":
                probes.append(f'{item["term"]}: {item["definition"]}')
            probes.extend(item.get("items", []))
            for field in ("text", "caption"):
                if item.get(field):
                    probes.append(item[field])
    missing = [value[:60] for value in probes if _stream(value) not in rendered]
    problems = [f"missing text: {value}" for value in missing]
    absent = table_words - Counter(_words(raw.stdout.decode()))
    if absent:
        problems.append(f"missing table text: {absent.most_common(5)}")
    for line in pdf_measure.for_pdf(pdf).line_boxes():
        mid = line.page_width / 2
        if line.x_min < 26 or line.x_max > line.page_width - 26 or (
            line.y_min < 805 and line.x_min < mid < line.x_max
        ):
            problems.append(f"page {line.page}: text outside column: {line.text[:45]}")
        if re.match(r"^(Figure|Photograph|Table) \d+\.", line.text):
            centre = (29 + mid - 8.5) / 2
            target = centre if line.centre < mid else line.page_width - centre
            if abs(line.centre - target) > 2:
                problems.append(f"page {line.page}: off-centre caption: {line.text[:45]}")
    if problems:
        return failed("cheatsheet", "VERIFY_FAILED", "; ".join(problems[:4]), problems=problems)
    return passed("cheatsheet", f"{len(probes)} text probes and sheet column bounds verified")
