"""`bookify setup`: one-step onboarding (Typst + skill for detected agents + doctor)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bookify.toolchain import skill_install
from bookify.toolchain.cli import main


def test_detect_platforms_reads_harness_markers(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".config" / "opencode").mkdir(parents=True)

    assert skill_install.detect_platforms(tmp_path) == ["claude", "opencode"]
    assert skill_install.detect_platforms(tmp_path / "empty") == []


def test_setup_installs_skill_only_for_detected_agents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".cursor").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    code = main(["setup", "--skip-typst", "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert payload["detectedPlatforms"] == ["cursor"]
    assert [item["platform"] for item in payload["skills"]] == ["cursor"]
    assert (tmp_path / ".cursor" / "skills" / "bookify" / "SKILL.md").is_file()
    assert "typst" not in payload
    assert code == (0 if payload["ok"] else 3)


def test_setup_falls_back_to_all_platforms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))

    main(["setup", "--skip-typst", "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert payload["detectedPlatforms"] == []
    assert len(payload["skills"]) == 5
