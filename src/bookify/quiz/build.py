"""Build a quiz as a printable PDF, an interactive offline HTML page, or both.

Both outputs come from the same validated `quiz.yaml`. Typst typesets the PDF
and also renders every formula to SVG for the HTML, so maths looks the same in
print and on screen. The HTML is one self-contained file: no network, no CDN,
fonts subset and embedded.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from bookify import runtime
from bookify.errors import BookifyError
from bookify.quiz import html as html_mod
from bookify.quiz import model
from bookify.toolchain import doctor, guard, pins, typst_install

FORMATS = ("pdf", "html", "both")
CREATION_TIMESTAMP = "1750000000"
COMPILE_TIMEOUT_SECONDS = 180
LETTERS = "ABCDEFGH"
MATH_EM_PT = 10.1  # tokens.type.body: the size the formula pages are set at


def _format_number(value: float) -> str:
    return f"{value:g}"


def answer_text(question: dict[str, Any]) -> str:
    """The answer as a reader sees it: option letters, True/False, a value, or accepted words."""
    kind = question["type"]
    answer = question["answer"]
    if kind in model.CHOICE_TYPES:
        ids = [option["id"] for option in question["options"]]
        chosen = [answer] if kind == "single" else answer
        return ", ".join(LETTERS[ids.index(item)] for item in sorted(chosen, key=ids.index))
    if kind == "truefalse":
        return "True" if answer else "False"
    if kind == "numeric":
        text = _format_number(answer["value"])
        if answer.get("tolerance"):
            text += f" ± {_format_number(answer['tolerance'])}"
        if answer.get("unit"):
            text += f" {answer['unit']}"
        return text
    if kind == "short":
        first, *others = answer
        return first + (f" (also accepted: {', '.join(others)})" if others else "")
    return answer


def heading(number: int, question: dict[str, Any]) -> str:
    pts = model.points(question)
    label = "point" if pts == 1 else "points"
    suffix = " · self-marked" if not model.scored(question) else ""
    return f"Question {number} · {_format_number(pts)} {label}{suffix}"


def _response_space(question: dict[str, Any]) -> dict[str, Any]:
    kind = question["type"]
    if kind in model.CHOICE_TYPES or kind == "truefalse":
        return {"kind": "choices", "lines": 0}
    if "responseSpace" in question:
        return dict(question["responseSpace"])
    lines = {"numeric": 2, "short": 2, "open": 6}[kind]
    return {"kind": "lines", "lines": lines, "lineStyle": "dotted"}


def print_document(quiz: model.Quiz) -> dict[str, Any]:
    questions = []
    for number, question in enumerate(quiz.questions, start=1):
        item: dict[str, Any] = {
            "id": question["id"],
            "heading": heading(number, question),
            "prompt": question["prompt"],
            "answerText": answer_text(question),
            "responseSpace": _response_space(question),
            "options": [],
        }
        for key in ("equation", "explanation", "explanationEquation"):
            if key in question:
                item[key] = question[key]
        if question["type"] == "open":
            item["answerLabel"] = "Model answer"
        if question["type"] in model.CHOICE_TYPES:
            item["options"] = [
                {"label": LETTERS[index], **{k: v for k, v in option.items() if k in ("text", "math")}}
                for index, option in enumerate(question["options"])
            ]
        elif question["type"] == "truefalse":
            item["options"] = [{"label": "A", "text": "True"}, {"label": "B", "text": "False"}]
            item["answerText"] = "A (True)" if question["answer"] else "B (False)"
        questions.append(item)
    count = len(questions)
    summary = f"{count} question{'s' if count != 1 else ''} · {_format_number(quiz.total_points())} points"
    return {
        "metadata": quiz.data["metadata"],
        "settings": quiz.settings,
        "summary": summary,
        "questions": questions,
    }


# --- Typst ------------------------------------------------------------------


def _stage(engine: Path, build_dir: Path) -> Path:
    stage = build_dir / "quiz-root"
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(engine / "typst", stage / "typst")
    (stage / ".cache" / "empty-pkg").mkdir(parents=True, exist_ok=True)
    return stage


def _compile(engine: Path, stage: Path, template: str, data: dict[str, Any], out: Path, *, svg: bool = False) -> None:
    lock = pins.load(engine / "toolchain.lock.json")
    resolved = typst_install.resolve_typst(engine, lock, allow_portable=True)
    if resolved is None:
        raise BookifyError("BUILD_FAILED", "typst binary missing; run 'bookify setup' or 'bookify toolchain install'", "typst")
    typst, _source = resolved
    data_name = Path(template).stem + ".json"
    (stage / data_name).write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    font_args = ["--font-path", str((engine / "assets" / "fonts").resolve())]
    if runtime.fonts_cache_dir().is_dir():
        font_args += ["--font-path", str(runtime.fonts_cache_dir())]
    command = [
        str(typst), "compile", "--ignore-system-fonts", "--ignore-embedded-fonts", *font_args,
        "--package-path", str((engine / "vendor" / "typst").resolve()),
        "--package-cache-path", ".cache/empty-pkg",
        "--root", ".", "--input", f"data=/{data_name}",
    ]
    command += ["--format", "svg"] if svg else ["--creation-timestamp", CREATION_TIMESTAMP, "--pdf-standard", "a-2b"]
    command += [f"typst/templates/{template}", str(out)]
    env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
    env["TYPST_PACKAGE_CACHE_PATH"] = str((stage / ".cache" / "empty-pkg").resolve())
    try:
        result = subprocess.run(
            command, cwd=stage, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", check=False, timeout=COMPILE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise BookifyError("BUILD_FAILED", f"typst compile timed out after {COMPILE_TIMEOUT_SECONDS}s", str(out)) from error
    if result.returncode != 0:
        raise BookifyError("BUILD_FAILED", result.stderr.strip()[:2000] or "typst compile failed", str(out))


def _math_items(quiz: model.Quiz) -> list[dict[str, Any]]:
    """Every formula in document order, each listed once."""
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, bool]] = set()

    def add(source: str, display: bool) -> None:
        if (source, display) not in seen:
            seen.add((source, display))
            items.append({"source": source, "display": display})

    for question in quiz.questions:
        if "equation" in question:
            add(question["equation"], True)
        for option in question.get("options", []):
            if "math" in option:
                add(option["math"], False)
        if "explanationEquation" in question:
            add(question["explanationEquation"], True)
    return items


_SVG_ID = re.compile(r'\bid="([^"]+)"')


def _clean_svg(svg: str, prefix: str) -> str:
    """Make one Typst SVG safe to inline beside others: unique ids, themeable ink."""
    svg = re.sub(r"<\?xml[^>]*\?>\s*", "", svg)
    ids = set(_SVG_ID.findall(svg))
    for ident in sorted(ids, key=len, reverse=True):
        svg = svg.replace(f'id="{ident}"', f'id="{prefix}{ident}"')
        svg = svg.replace(f'href="#{ident}"', f'href="#{prefix}{ident}"')
        svg = svg.replace(f"url(#{ident})", f"url(#{prefix}{ident})")
    svg = re.sub(r'(fill|stroke)="#000000"', r'\1="currentColor"', svg)
    # Size in em of the body face so formulas scale with the page text.
    svg = re.sub(
        r'(<svg[^>]*?\b(?:width|height))="([\d.]+)pt"',
        lambda m: f'{m.group(1)}="{float(m.group(2)) / MATH_EM_PT:.4f}em"',
        svg,
        count=1,
    )
    svg = re.sub(
        r'(<svg[^>]*?\b(?:width|height))="([\d.]+)pt"',
        lambda m: f'{m.group(1)}="{float(m.group(2)) / MATH_EM_PT:.4f}em"',
        svg,
        count=1,
    )
    return svg.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1)


def _render_math(engine: Path, stage: Path, items: list[dict[str, Any]]) -> dict[tuple[str, bool], str]:
    if not items:
        return {}
    out_dir = stage / "math-svg"
    out_dir.mkdir(exist_ok=True)
    _compile(engine, stage, "quiz-math.typ", {"math": items}, out_dir / "m-{0p}.svg", svg=True)
    pages = sorted(out_dir.glob("m-*.svg"))
    if len(pages) != len(items):
        raise BookifyError("BUILD_FAILED", f"expected {len(items)} formula pages, typst wrote {len(pages)}", str(out_dir))
    return {
        (item["source"], item["display"]): _clean_svg(page.read_text(encoding="utf-8"), f"m{index}-")
        for index, (item, page) in enumerate(zip(items, pages))
    }


# --- Fonts for the HTML -----------------------------------------------------

FONT_FACES = (
    ("Spectral-Regular.ttf", 400, "normal"),
    ("Spectral-Italic.ttf", 400, "italic"),
    ("Spectral-SemiBold.ttf", 600, "normal"),
)


def _font_faces(engine: Path, text: str) -> str:
    import logging

    from fontTools import subset
    from fontTools.ttLib import TTFont

    logging.getLogger("fontTools.subset").setLevel(logging.ERROR)

    rules = []
    for filename, weight, style in FONT_FACES:
        path = engine / "assets" / "fonts" / filename
        if not path.is_file():
            continue
        options = subset.Options()
        options.flavor = "woff"
        options.layout_features = ["kern", "liga", "onum", "pnum"]
        font = TTFont(str(path), recalcTimestamp=False)
        subsetter = subset.Subsetter(options)
        subsetter.populate(text=text)
        subsetter.subset(font)
        font.flavor = "woff"
        buffer = io.BytesIO()
        font.save(buffer)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        rules.append(
            "@font-face{font-family:'Bookify Spectral';"
            f"src:url(data:font/woff;base64,{encoded}) format('woff');"
            f"font-weight:{weight};font-style:{style};font-display:swap}}"
        )
    return "\n".join(rules)


# --- Checks -----------------------------------------------------------------


def _squash(text: str) -> str:
    return re.sub(r"[\s\-\u00ad\u2010\u2011]+", "", text).lower()


def _check_pdf(pdf: Path, document: dict[str, Any]) -> dict[str, Any]:
    try:
        text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise BookifyError("BUILD_FAILED", f"poppler could not read the quiz PDF: {error}", str(pdf)) from error
    pages = int(re.search(r"^Pages:\s+(\d+)", info, re.M).group(1))
    flat = _squash(text)
    missing = [
        question["id"] for question in document["questions"]
        if _squash(" ".join(question["prompt"].split()[:8])) not in flat
    ]
    return {"pages": pages, "missingPrompts": missing}


def _check_html(markup: str, quiz: model.Quiz) -> dict[str, Any]:
    missing = [q["id"] for q in quiz.questions if f'data-question="{q["id"]}"' not in markup]
    external = sorted(set(re.findall(r'(?:src|href)="(https?:[^"]+)"', markup)))
    return {"missingQuestions": missing, "externalResources": external}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- Entry point --------------------------------------------------------------


def build_set(set_path: Path, out_dir: Path, build_dir: Path, *, fmt: str, offline: bool, engine: Path | None = None) -> dict[str, Any]:
    """Build every quiz in a set and, for HTML, the menu page that links them."""
    quiz_set = model.load_set(set_path)
    engine = (engine or runtime.engine_root()).resolve()
    reports = [
        build(quiz, out_dir, build_dir / quiz.id, fmt=fmt, offline=offline, engine=engine)
        for quiz in quiz_set.quizzes
    ]
    report: dict[str, Any] = {
        "quizzes": reports,
        "questions": sum(r["questions"] for r in reports),
        "gate": "pass" if all(r["gate"] == "pass" for r in reports) else "fail",
    }
    if fmt in ("html", "both"):
        text = json.dumps([quiz_set.metadata, [q.data["metadata"] for q in quiz_set.quizzes]], ensure_ascii=False)
        page = out_dir.resolve() / model.MENU_PAGE
        page.write_text(html_mod.render_menu(quiz_set, _font_faces(engine, text + html_mod.UI_TEXT)), encoding="utf-8")
        report["menu"] = {"path": str(page), "sha256": _sha256(page)}
    return report


def build(source: Path | model.Quiz, out_dir: Path, build_dir: Path, *, fmt: str, offline: bool, engine: Path | None = None) -> dict[str, Any]:
    if not offline:
        raise BookifyError("BUILD_FAILED", "publishing requires --offline", "--offline")
    if fmt not in FORMATS:
        raise BookifyError("INPUT_INVALID", f"format must be one of {', '.join(FORMATS)}", "--format")
    quiz = source if isinstance(source, model.Quiz) else model.load(source)
    engine = (engine or runtime.engine_root()).resolve()
    doctor.run_or_fail(engine, engine / "toolchain.lock.json")
    out_dir = out_dir.resolve()
    build_dir = build_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "quiz": quiz.id,
        "mode": quiz.data["mode"],
        "questions": len(quiz.questions),
        "points": quiz.total_points(),
        "outputs": {},
        "issues": [],
    }
    with guard.offline():
        stage = _stage(engine, build_dir)
        if fmt in ("pdf", "both"):
            document = print_document(quiz)
            pdf = out_dir / f"{quiz.id}.pdf"
            _compile(engine, stage, "quiz.typ", document, pdf)
            checks = _check_pdf(pdf, document)
            report["outputs"]["pdf"] = {"path": str(pdf), "sha256": _sha256(pdf), **checks}
            report["issues"] += [f"pdf: prompt of {qid} not found in text layer" for qid in checks["missingPrompts"]]
        if fmt in ("html", "both"):
            svgs = _render_math(engine, stage, _math_items(quiz))
            text = json.dumps(quiz.data, ensure_ascii=False) + html_mod.UI_TEXT
            markup = html_mod.render(quiz, svgs, _font_faces(engine, text), answer_text, heading)
            page = out_dir / f"{quiz.id}.html"
            page.write_text(markup, encoding="utf-8")
            checks = _check_html(markup, quiz)
            report["outputs"]["html"] = {"path": str(page), "sha256": _sha256(page), "bytes": page.stat().st_size, **checks}
            report["issues"] += [f"html: question {qid} missing" for qid in checks["missingQuestions"]]
            report["issues"] += [f"html: external resource {url}" for url in checks["externalResources"]]
        report["networkAttempts"] = guard.attempts()

    report["gate"] = "pass" if not report["issues"] and report["networkAttempts"] == 0 else "fail"
    (build_dir / "quiz-report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
