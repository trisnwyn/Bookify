"""`bookify quiz`: one quiz.yaml, printable PDF and/or offline interactive HTML."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from bookify.errors import BookifyError
from bookify.quiz import build as quiz_build
from bookify.quiz import model
from bookify.toolchain.cli import main

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "schemas" / "examples" / "quiz.yaml"


def example() -> dict:
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "quiz.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def test_example_quiz_is_valid() -> None:
    quiz = model.load(EXAMPLE)
    assert len(quiz.questions) == 6
    assert quiz.total_points() == 7
    assert quiz.auto_points() == 5


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d["questions"][0].update(answer="z"), "unknown option"),
        (lambda d: d["questions"].append(copy.deepcopy(d["questions"][0])), "duplicate question id"),
        (lambda d: d["questions"][1].update(equation="#read(\"x\")"), "plain Typst math"),
        (lambda d: d["questions"][2].update(answer="yes"), ""),
        (lambda d: d.update(mode="source-faithful") or d["questions"][0].pop("sources"), "anchor every question"),
        (lambda d: d["questions"][0]["options"][1].update(id="a"), "option ids must be unique"),
    ],
)
def test_invalid_quizzes_are_rejected(tmp_path: Path, mutate, message: str) -> None:
    data = example()
    mutate(data)
    with pytest.raises(BookifyError) as error:
        model.load(write(tmp_path, data))
    assert error.value.code == "SCHEMA_INVALID"
    assert message in error.value.message


def test_answer_text_reads_like_a_key() -> None:
    questions = {q["id"]: q for q in example()["questions"]}
    assert quiz_build.answer_text(questions["ridge-normal-equations"]) == "B"
    assert quiz_build.answer_text(questions["lasso-properties"]) == "A, C"
    assert quiz_build.answer_text(questions["soft-threshold"]) == "1.3 ± 0.001"
    assert quiz_build.answer_text(questions["fista-rate"]) == "FISTA (also accepted: fast ISTA)"


def test_cli_check_reports_counts(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["quiz", "check", "--quiz", str(EXAMPLE), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"ok": True, "id": "regularised-regression-check", "mode": "teachable", "questions": 6, "points": 7.0}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out = tmp_path_factory.mktemp("quiz")
    first = quiz_build.build(EXAMPLE, out / "a" / "dist", out / "a" / "build", fmt="both", offline=True)
    second = quiz_build.build(EXAMPLE, out / "b" / "dist", out / "b" / "build", fmt="both", offline=True)
    return {"first": first, "second": second}


def test_build_both_formats_passes_the_gate(built: dict) -> None:
    report = built["first"]
    assert report["gate"] == "pass", report["issues"]
    assert report["networkAttempts"] == 0
    assert report["outputs"]["pdf"]["pages"] >= 2  # questions, then the answer key
    assert report["outputs"]["pdf"]["missingPrompts"] == []
    assert report["outputs"]["html"]["externalResources"] == []


def test_builds_are_byte_identical(built: dict) -> None:
    for fmt in ("pdf", "html"):
        assert built["first"]["outputs"][fmt]["sha256"] == built["second"]["outputs"][fmt]["sha256"], fmt


def test_pdf_prints_an_answer_key(built: dict) -> None:
    text = subprocess.run(
        ["pdftotext", built["first"]["outputs"]["pdf"]["path"], "-"], capture_output=True, text=True, check=True
    ).stdout
    assert "Answer key" in text
    assert "Model answer" in text


def test_html_is_self_contained(built: dict) -> None:
    markup = Path(built["first"]["outputs"]["html"]["path"]).read_text(encoding="utf-8")
    assert "@font-face" in markup and "data:font/woff;base64," in markup
    assert markup.count('role="math"') == 5  # every formula (3 options, 2 equations) is inlined
    assert not re.search(r"<(?:script|link|img)[^>]+(?:src|href)=\"https?:", markup)
    ids = re.findall(r'\bid="([^"]+)"', markup)
    assert len(ids) == len(set(ids)), "inlined SVGs must not collide on element ids"
    for question in example()["questions"]:
        assert f'data-question="{question["id"]}"' in markup


def test_answer_key_can_be_left_out_of_the_pdf(tmp_path: Path) -> None:
    data = example()
    data["settings"]["answerKey"] = "none"
    report = quiz_build.build(write(tmp_path, data), tmp_path / "dist", tmp_path / "build", fmt="pdf", offline=True)
    text = subprocess.run(["pdftotext", report["outputs"]["pdf"]["path"], "-"], capture_output=True, text=True, check=True).stdout
    assert "Answer key" not in text
    assert "html" not in report["outputs"]


def test_build_requires_offline(tmp_path: Path) -> None:
    with pytest.raises(BookifyError):
        quiz_build.build(EXAMPLE, tmp_path, tmp_path, fmt="html", offline=False)


GRADER = r"""
// Run the page's own script without a DOM and score responses with it.
const fs = require('fs');
const markup = fs.readFileSync(process.argv[2], 'utf8');
const script = markup.match(/<script>([\s\S]*?)<\/script>/)[1];
const data = JSON.parse(markup.match(/<script type="application\/json" id="quiz-data">([\s\S]*?)<\/script>/)[1]);
eval(script);
const answers = JSON.parse(process.argv[3]);
const responses = {};
for (const [id, a] of Object.entries(answers)) {
  responses[id] = Array.isArray(a) || ['b', 'a', 'true', 'false'].includes(a) && data.questions.find(q => q.id === id).type !== 'short'
    ? {values: [].concat(a)} : {text: a};
}
const result = globalThis.BookifyQuiz.score(data, responses);
console.log(result.line + ' · ' + (result.passed ? 'Pass' : 'Not yet passed'));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ({"ridge-normal-equations": "b", "lasso-properties": ["convex", "sparse"], "condition-squared": "true",
          "soft-threshold": "1,3", "fista-rate": "  fista "}, "5 of 5 points (100%) · Pass"),
        ({"ridge-normal-equations": "a", "lasso-properties": ["convex"], "condition-squared": "true",
          "soft-threshold": "1.31", "fista-rate": "ISTA"}, "1 of 5 points (20%) · Not yet passed"),
    ],
)
def test_interactive_grading(built: dict, tmp_path: Path, answers: dict, expected: str) -> None:
    grader = tmp_path / "grader.js"
    grader.write_text(GRADER, encoding="utf-8")
    result = subprocess.run(
        ["node", str(grader), built["first"]["outputs"]["html"]["path"], json.dumps(answers)],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == f"Your score: {expected}"


def test_html_offers_practice_and_exam_modes(built: dict) -> None:
    markup = Path(built["first"]["outputs"]["html"]["path"]).read_text(encoding="utf-8")
    # No start screen: the page opens in practice, and tabs switch modes.
    assert '<body data-mode="practice">' in markup
    assert 'role="tab" data-tab="practice" aria-selected="true"' in markup
    assert 'role="tab" data-tab="exam" aria-selected="false"' in markup
    assert "data-start=" not in markup and "mode-tile" not in markup
    # The tab icon is embedded, so a saved file needs no network.
    assert '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,' in markup
    # Previous/next are icon-only, labelled for assistive tech.
    assert 'id="prev" aria-label="Previous question"' in markup and 'id="next" aria-label="Skip question"' in markup
    for control in ('id="scramble"', 'id="prev"', 'id="next"', 'id="submit"', 'id="practise-missed"'):
        assert control in markup
    # Single-choice and true/false reveal on selection in practice, so they carry no Check button.
    single = markup.split('id="q-ridge-normal-equations"')[1].split("</section>")[0]
    assert 'class="btn btn-primary check"' not in single
    multiple = markup.split('id="q-lasso-properties"')[1].split("</section>")[0]
    assert 'class="btn btn-primary check"' in multiple


def test_menu_link_and_saved_progress_are_opt_in(built: dict, tmp_path: Path) -> None:
    plain = Path(built["first"]["outputs"]["html"]["path"]).read_text(encoding="utf-8")
    assert 'class="home"' not in plain and '"save":' not in plain

    data = example()
    data["settings"]["home"] = "start-here.html"
    report = quiz_build.build(write(tmp_path, data), tmp_path / "dist", tmp_path / "build", fmt="html", offline=True)
    markup = Path(report["outputs"]["html"]["path"]).read_text(encoding="utf-8")
    assert report["gate"] == "pass", report["issues"]
    assert '<a class="home" href="start-here.html">' in markup and '"save":' in markup


@pytest.mark.parametrize("home", ["https://example.com/a.html", "javascript:alert(1)", "../menu.html"])
def test_menu_link_must_be_a_neighbouring_page(tmp_path: Path, home: str) -> None:
    data = example()
    data["settings"]["home"] = home
    with pytest.raises(BookifyError):
        model.load(write(tmp_path, data))


def test_shuffle_moves_options_but_not_answers(tmp_path: Path) -> None:
    data = example()
    plain = model.load(write(tmp_path, data)).questions
    data["settings"]["shuffleOptions"] = True
    path = write(tmp_path, data)
    first, second = model.load(path).questions, model.load(path).questions
    assert first == second
    for before, after in zip(plain, first):
        assert before["answer"] == after["answer"]
        assert sorted(o["id"] for o in before.get("options", [])) == sorted(o["id"] for o in after.get("options", []))


def test_cli_builds_a_set_without_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(tmp_path, example())
    menu = tmp_path / "set.yaml"
    menu.write_text(yaml.safe_dump({"schemaVersion": "1.0", "metadata": {"title": "Course"}, "quizzes": ["quiz.yaml"]}))
    args = ["quiz", "build", "--set", str(menu), "--format", "html", "--offline",
            "--out-dir", str(tmp_path / "dist"), "--build-dir", str(tmp_path / "build")]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "start-here.html" in out and "gate: pass" in out


def test_quiz_set_builds_a_linked_menu(tmp_path: Path) -> None:
    write(tmp_path, example())
    menu = tmp_path / "set.yaml"
    menu.write_text(yaml.safe_dump({"schemaVersion": "1.0", "metadata": {"title": "Course <1>"}, "quizzes": ["quiz.yaml"]}))
    report = quiz_build.build_set(menu, tmp_path / "dist", tmp_path / "build", fmt="html", offline=True)
    assert report["gate"] == "pass"
    front = Path(report["menu"]["path"]).read_text(encoding="utf-8")
    assert 'href="regularised-regression-check.html"' in front and "Course &lt;1&gt;" in front
    page = Path(report["quizzes"][0]["outputs"]["html"]["path"]).read_text(encoding="utf-8")
    assert '<a class="home" href="start-here.html">' in page
