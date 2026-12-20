"""End-to-end reference sheets, including overflow and illustrated material."""

from pathlib import Path
import uuid

import pytest

from bookify.manuscript import model
from bookify.publish import typst_driver
from bookify.verify.checks import cheatsheet
from bookify.verify.checks.pages import page_texts

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("source", "pages"), [
    ("agent-skill/teachable/book.yaml", 1),
    ("specimen.yaml", 2),
])
def test_cheatsheet(source: str, pages: int) -> None:
    path = ROOT / "content" / source
    work = ROOT / ".cache" / f"sheet-{uuid.uuid4().hex}"
    result = typst_driver.build(path, work / "sheet.pdf", work, offline=True, cheatsheet=True)
    assert result.report["layout"] == "cheatsheet"
    assert result.report["cover"] is None
    assert result.report["pdf"]["pages"] == pages
    first = page_texts(result.pdf)[0]
    assert "Contents" not in first
    assert "Chapter 1" in first
    check = cheatsheet.check(result.pdf, model.load(path))
    assert check.ok, check.detail


def _build_sheet(blocks: list[dict], title: str = "Reference"):
    import yaml

    work = ROOT / ".cache" / f"sheet-{uuid.uuid4().hex}"
    work.mkdir(parents=True)
    source = work / "quick reference.yaml"
    data = {
        "schemaVersion": "1.0", "revision": 2, "id": "sheet-test",
        "metadata": {"title": title, "languages": ["en"]},
        "sections": [{"id": "sec-test", "title": "Terms", "blocks": blocks}],
    }
    source.write_text(yaml.safe_dump(data, allow_unicode=True))
    result = typst_driver.build(source, work / "quick reference.pdf", work, offline=True, cheatsheet=True)
    return result.pdf, model.load(source)


def test_long_title_and_ordered_list_with_unicode() -> None:
    pdf, manuscript = _build_sheet([
        {"id": "b-list", "type": "list", "ordered": True, "items": ["Định nghĩa", "Điều kiện"]},
    ], title="Reference for conditions, assumptions and exceptions in the field " * 3)
    assert len(page_texts(pdf)) == 1
    check = cheatsheet.check(pdf, manuscript)
    assert check.ok, check.detail


def test_long_table_continues_across_pages() -> None:
    pdf, manuscript = _build_sheet([
        {"id": "b-table", "type": "table", "header": ["Index", "Value"],
         "rows": [[str(i), f"Entry-{i:03}"] for i in range(160)], "caption": "Measured values."}
    ])
    pages = page_texts(pdf)
    assert len(pages) > 1
    assert "Entry-000" in pages[0] and "Entry-159" in pages[-1]
    check = cheatsheet.check(pdf, manuscript)
    assert check.ok, check.detail


def test_overwide_equation_fails_column_check() -> None:
    pdf, manuscript = _build_sheet([
        {"id": "b-eq", "type": "equation", "typst": " + ".join(["x"] * 45)},
    ])
    check = cheatsheet.check(pdf, manuscript)
    assert not check.ok
    assert "outside column" in check.detail


def test_few_tall_rows_can_break_across_columns() -> None:
    pdf, manuscript = _build_sheet([
        {"id": "b-tall", "type": "table", "header": ["Topic", "Details"],
         "rows": [[f"Topic {i}", "Keep every condition and exception. " * 19 + f"End-{i}"]
                  for i in range(6)], "caption": "Notes by topic."},
    ])
    pages = page_texts(pdf)
    assert all(f"End-{i}" in "\n".join(pages) for i in range(6))
    check = cheatsheet.check(pdf, manuscript)
    assert check.ok, check.detail
