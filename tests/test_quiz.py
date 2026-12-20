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
from bookify.quiz import html as quiz_html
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
    assert markup.count("<svg") == 5  # every formula (3 options, 2 equations) is inlined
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
// A minimal DOM, enough to run the page's own script and click through it.
const fs = require('fs');
const markup = fs.readFileSync(process.argv[2], 'utf8');
const script = fs.readFileSync(process.argv[3], 'utf8');
const payload = JSON.parse(markup.match(/<script type="application\/json" id="quiz-data">([\s\S]*?)<\/script>/)[1]);
function el(props){ return Object.assign({hidden:false, textContent:'', className:'', dataset:{}, value:'', checked:false,
  classList:{toggle(){}, add(){}, remove(){}}, listeners:{}, addEventListener(t,f){ this.listeners[t]=f; },
  querySelector(){ return null; }, querySelectorAll(){ return []; }, focus(){} }, props); }
const sections = payload.questions.map(q => {
  const inputs = [];
  const opts = (q.type === 'truefalse') ? ['true','false'] : (q.type === 'single' || q.type === 'multiple') ? (markup.match(new RegExp('name="' + q.id + '" value="([^"]+)"', 'g')) || []).map(m => m.match(/value="([^"]+)"/)[1]) : [];
  opts.forEach(v => inputs.push(el({type:'choice', value:v})));
  const field = el({value:''});
  const parts = {verdict: el({}), explain: el({hidden:true}), check: el({})};
  const labels = inputs.map(i => el({querySelector(){ return i; }}));
  return el({dataset:{question:q.id}, inputs, field, parts,
    querySelector(sel){ if (sel === '.verdict') return parts.verdict; if (sel === '.explain') return parts.explain; if (sel === '.check') return parts.check;
      if (sel.startsWith('input[type=text]')) return (q.type === 'numeric' || q.type === 'short' || q.type === 'open') ? field : null; return null; },
    querySelectorAll(sel){ if (sel.startsWith('input[type=radio]')) return inputs; if (sel === '.option') return labels; return []; } });
});
const root = el({querySelectorAll(sel){ return sel === '.question' ? sections : []; }, classList:{add(){}}});
const score = el({hidden:true}); const progress = el({}); const submit = el({}); const reset = el({});
global.window = {scrollTo(){}};
global.document = { getElementById(id){ return id === 'quiz-data' ? {textContent: JSON.stringify(payload)} : id === 'submit' ? submit : reset; },
  querySelector(sel){ return sel === 'main' ? root : sel === '.score' ? score : sel === '.progress' ? progress : null; } };
eval(script);
const answers = JSON.parse(process.argv[4]);
sections.forEach(s => { const a = answers[s.dataset.question]; if (a === undefined) return;
  if (typeof a === 'string' && s.field && !s.inputs.length) s.field.value = a; else [].concat(a).forEach(v => s.inputs.forEach(i => { if (i.value === v) i.checked = true; })); });
submit.listeners.click();
console.log(score.textContent);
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
    script = tmp_path / "page.js"
    script.write_text(quiz_html.SCRIPT, encoding="utf-8")
    result = subprocess.run(
        ["node", str(grader), built["first"]["outputs"]["html"]["path"], str(script), json.dumps(answers)],
        capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == f"Your score: {expected}"
