"""Every cover carries an illustration: the mockup library and the build nudge."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path

import pytest
import yaml

from bookify.authoring import covers
from bookify.errors import BookifyError
from bookify.manuscript import model
from bookify.publish import typst_driver
from bookify.toolchain import cli
from bookify.verify.checks import cover as cover_check
from helpers import ROOT

MOCKUPS = ["cover-bird", "cover-bull", "cover-chick", "cover-octopus", "cover-owl", "cover-possums"]


def _book(workspace: Path, cover: dict[str, str] | None) -> Path:
    metadata: dict[str, object] = {"title": "Illustrated Cover", "languages": ["en"]}
    if cover:
        metadata["cover"] = cover
    path = workspace / "book.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schemaVersion": "1.0",
                "revision": 1,
                "id": "cover-art-book",
                "metadata": metadata,
                "sections": [
                    {"id": "sec-a", "title": "Chapter", "blocks": [{"id": "b-a", "type": "paragraph", "text": "Text."}]}
                ],
            },
            sort_keys=False,
        )
    )
    return path


def test_library_is_complete_safe_and_packaged() -> None:
    assert [record.id for record in covers.mockups()] == MOCKUPS
    targets = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["hatch"]["build"]["targets"]
    for mockup in MOCKUPS:
        directory = ROOT / "assets" / "illustrations" / mockup
        svg = (directory / f"{mockup}.svg").read_bytes()
        record = yaml.safe_load((directory / "record.yaml").read_text())
        assert record["sha256"] == hashlib.sha256(svg).hexdigest()
        for banned in (b"<script", b"<image", b"href", b"<text", b"<rect"):
            assert banned not in svg
        source = f"assets/illustrations/{mockup}"
        assert f"/{source}" in targets["sdist"]["only-include"]
        assert targets["wheel"]["force-include"][source] == f"bookify/_data/{source}"


def test_cover_use_copies_once_and_refuses_unknown_ids(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    command = ["cover", "use", "cover-owl", "--workspace", str(tmp_path), "--json"]
    assert cli.main(command) == 0
    assert json.loads(capsys.readouterr().out)["reused"] is False
    assert cli.main(command) == 0
    assert json.loads(capsys.readouterr().out)["reused"] is True
    with pytest.raises(BookifyError):
        covers.use("../photo-1", tmp_path)


@pytest.mark.parametrize("composition", ["cover-1", "cover-2", "cover-4", "cover-5", "cover-6", "cover-7"])
def test_mockup_renders_on_every_art_bearing_cover(tmp_path: Path, composition: str) -> None:
    artwork = MOCKUPS[int(composition[-1]) % len(MOCKUPS)]
    covers.use(artwork, tmp_path)
    path = _book(tmp_path, {"composition": composition, "artwork": artwork})
    result = typst_driver.build(path, tmp_path / "out.pdf", tmp_path / "build", offline=True, workspace=tmp_path)
    assert result.report["cover"]["artwork"] == "present"
    assert not any(warning.startswith("cover:") for warning in result.report["warnings"])
    check = cover_check.check(result.pdf, model.load(path, workspace=tmp_path))
    assert check.ok, check.evidence


@pytest.mark.parametrize("cover", [None, {"composition": "cover-1"}])
def test_build_warns_when_the_cover_has_no_illustration(tmp_path: Path, cover: dict[str, str] | None) -> None:
    path = _book(tmp_path, cover)
    result = typst_driver.build(path, tmp_path / "out.pdf", tmp_path / "build", offline=True, workspace=tmp_path)
    assert any(warning.startswith("cover: no illustration") for warning in result.report["warnings"])


def test_skill_requires_a_cover_illustration() -> None:
    skill = (ROOT / "skills" / "bookify" / "SKILL.md").read_text()
    guide = (ROOT / "skills" / "bookify" / "references" / "visual-design.md").read_text()
    assert "Always illustrate the cover" in skill
    for mockup in MOCKUPS:
        assert mockup in guide
