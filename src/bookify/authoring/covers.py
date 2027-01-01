"""Ready-made cover artwork: the fallback when a topic is hard to illustrate.

Every cover carries an illustration. The author draws an SVG for the book first;
a mockup from this library is used only when the subject does not picture well.
Each mockup is an ordinary illustration record under the engine's
`assets/illustrations/cover-*`, copied unchanged into the book.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from bookify import runtime
from bookify.errors import BookifyError
from bookify.publish import rights

PREFIX = "cover-"


def _library(engine: Path) -> Path:
    return engine / "assets" / "illustrations"


def mockups(engine: Path | None = None) -> list[rights.Illustration]:
    root = engine or runtime.engine_root()
    return [
        rights.load(root, record.parent.name)
        for record in sorted(_library(root).glob(f"{PREFIX}*/record.yaml"))
    ]


def use(mockup_id: str, book_root: Path, engine: Path | None = None) -> dict[str, object]:
    """Copy one mockup and its rights record into the book's illustrations."""
    root = engine or runtime.engine_root()
    available = [record.id for record in mockups(root)]
    if mockup_id not in available:
        raise BookifyError(
            "INPUT_INVALID",
            f"unknown cover mockup: {mockup_id}; choose one of {', '.join(available)}",
            mockup_id,
        )
    if not book_root.is_dir():
        raise BookifyError("INPUT_INVALID", f"book directory not found: {book_root}", str(book_root))
    source = _library(root) / mockup_id
    target = book_root / "assets" / "illustrations" / mockup_id
    reused = target.exists()
    if not reused:
        shutil.copytree(source, target)
    record = rights.load(book_root, mockup_id)
    return {"ok": True, "artwork": record.id, "path": record.path, "alt": record.alt, "reused": reused}
