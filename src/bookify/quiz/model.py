"""Load and validate a quiz manuscript (`quiz.yaml`).

Shape lives in `schemas/quiz.schema.json`; the cross-field rules live here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match

from bookify import runtime
from bookify.errors import BookifyError

CHOICE_TYPES = ("single", "multiple")
# Typst math is evaluated by the template. Code mode, nested math and escapes
# could reach files or scripting, so the quiz language stays plain math.
FORBIDDEN_MATH = ("#", "$", "\\")
DEFAULT_SETTINGS = {"answerKey": "end", "nameField": True}


@dataclass(frozen=True)
class Quiz:
    path: Path
    data: dict[str, Any]

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def questions(self) -> list[dict[str, Any]]:
        return self.data["questions"]

    @property
    def settings(self) -> dict[str, Any]:
        return {**DEFAULT_SETTINGS, **self.data.get("settings", {})}

    def total_points(self) -> float:
        return sum(points(question) for question in self.questions)

    def auto_points(self) -> float:
        """Points the interactive quiz can mark by itself (open answers are self-marked)."""
        return sum(points(question) for question in self.questions if scored(question))


def points(question: dict[str, Any]) -> float:
    return float(question.get("points", 1))


def scored(question: dict[str, Any]) -> bool:
    """Open questions are self-assessed against a model answer, never auto-scored."""
    return question["type"] != "open"


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    path = runtime.engine_root() / "schemas" / "quiz.schema.json"
    if not path.is_file():
        raise BookifyError("INPUT_INVALID", f"quiz schema missing: {path}", str(path))
    return json.loads(path.read_text(encoding="utf-8"))


def _math_fields(question: dict[str, Any]) -> list[tuple[str, str]]:
    fields = [(key, question[key]) for key in ("equation", "explanationEquation") if key in question]
    for index, option in enumerate(question.get("options", [])):
        if "math" in option:
            fields.append((f"options/{index}/math", option["math"]))
    return fields


def validate(data: Any) -> None:
    error = best_match(Draft202012Validator(load_schema()).iter_errors(data))
    if error is not None:
        locator = "/".join(str(part) for part in error.absolute_path) or "<root>"
        raise BookifyError("SCHEMA_INVALID", error.message, locator)

    seen: set[str] = set()
    for index, question in enumerate(data["questions"]):
        where = f"questions/{index}"
        qid = question["id"]
        if qid in seen:
            raise BookifyError("SCHEMA_INVALID", f"duplicate question id {qid!r}", where)
        seen.add(qid)

        for field, value in _math_fields(question):
            if any(token in value for token in FORBIDDEN_MATH):
                raise BookifyError(
                    "SCHEMA_INVALID", "math must be plain Typst math without '#', '$' or backslashes", f"{where}/{field}"
                )

        kind = question["type"]
        if kind in CHOICE_TYPES:
            ids = [option["id"] for option in question["options"]]
            if len(ids) != len(set(ids)):
                raise BookifyError("SCHEMA_INVALID", "option ids must be unique", f"{where}/options")
            shown = [(o.get("text", "").strip().casefold(), o.get("math", "")) for o in question["options"]]
            if len(shown) != len(set(shown)):
                raise BookifyError("SCHEMA_INVALID", "two options read the same", f"{where}/options")
            answers = [question["answer"]] if kind == "single" else question["answer"]
            missing = [answer for answer in answers if answer not in ids]
            if missing:
                raise BookifyError("SCHEMA_INVALID", f"answer names unknown option(s): {', '.join(missing)}", f"{where}/answer")

        if data["mode"] == "source-faithful" and not question.get("sources"):
            raise BookifyError(
                "SCHEMA_INVALID",
                "source-faithful quizzes anchor every question to the source (add `sources`)",
                f"{where}/sources",
            )


def load(path: Path) -> Quiz:
    path = Path(path)
    if not path.is_file():
        raise BookifyError("INPUT_INVALID", f"quiz not found: {path}", str(path))
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise BookifyError("SCHEMA_INVALID", f"quiz is not valid YAML: {error}", str(path)) from error
    validate(data)
    if data.get("settings", {}).get("shuffleOptions"):
        _shuffle_options(data)
    return Quiz(path=path.resolve(), data=data)


def _shuffle_options(data: dict[str, Any]) -> None:
    """Reorder choices by hash: no answer position to guess, identical every build."""
    for question in data["questions"]:
        if question["type"] in CHOICE_TYPES:
            question["options"].sort(
                key=lambda o: hashlib.sha256(f"{data['id']}/{question['id']}/{o['id']}".encode()).digest()
            )


MENU_PAGE = "start-here.html"


@dataclass(frozen=True)
class QuizSet:
    metadata: dict[str, Any]
    quizzes: list[Quiz]


def load_set(path: Path) -> QuizSet:
    """A menu file naming the quizzes beside it. Each one links back to the menu."""
    path = Path(path)
    if not path.is_file():
        raise BookifyError("INPUT_INVALID", f"quiz set not found: {path}", str(path))
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise BookifyError("SCHEMA_INVALID", f"quiz set is not valid YAML: {error}", str(path)) from error
    schema = json.loads((runtime.engine_root() / "schemas" / "quiz-set.schema.json").read_text(encoding="utf-8"))
    error = best_match(Draft202012Validator(schema).iter_errors(data))
    if error is not None:
        locator = "/".join(str(part) for part in error.absolute_path) or "<root>"
        raise BookifyError("SCHEMA_INVALID", error.message, locator)
    quizzes = [load(path.parent / name) for name in data["quizzes"]]
    ids = [quiz.id for quiz in quizzes]
    if len(ids) != len(set(ids)) or MENU_PAGE.removesuffix(".html") in ids:
        raise BookifyError("SCHEMA_INVALID", "quiz ids in a set must be unique and not 'start-here'", "quizzes")
    for quiz in quizzes:
        quiz.data.setdefault("settings", {})["home"] = MENU_PAGE
    return QuizSet(metadata=data["metadata"], quizzes=quizzes)
