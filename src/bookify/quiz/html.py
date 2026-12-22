"""Render a quiz as one self-contained, offline, interactive HTML page.

The page opens in practice mode; tabs in the top bar switch between:

* **Practice** - one question at a time. A single-choice or true/false answer
  is revealed the moment an option is chosen; multiple-choice, numeric and text
  answers are revealed on "Check" (or Enter). Previous / Next and keyboard
  shortcuts move through the deck, "Scramble" reshuffles questions and options,
  and the end screen offers to practise the missed questions again.
* **Exam** - every question on one page, nothing revealed until "Submit quiz";
  then every answer, explanation and the score against the pass mark.

Bookify's type (Spectral, STIX Two Math via SVG) and navy accent carry the
brand. Nothing is fetched. With `settings.home` the page belongs to a set of
quizzes: it links back to that menu page and keeps practice progress in the
browser's localStorage, so leaving and returning resumes. Without it nothing is
stored. The answers ship inside the page, so it
suits self-study and practice, not a proctored exam.
"""

from __future__ import annotations

import hashlib
import json
from html import escape
from typing import Any, Callable

from bookify.quiz import model

LETTERS = "ABCDEFGH"
# Every string the interface itself can show, so the font subset covers it.
UI_TEXT = (
    "Practice Exam Mode Scramble Shuffled Previous Next Skip Finish Check "
    "Show model answer I got it I missed it Correct Incorrect Not answered Skipped Correct answer Model answer "
    "Compare your answer with the model answer. Your score points Passed Not passed yet Results Try again "
    "Submit quiz Submit anyway? unanswered question questions Question of answered correct wrong "
    "Select one answer. Select all that apply. Enter a number. Type your answer. Write your answer. "
    "Self-marked point Pass mark marked automatically Practice complete Practise missed "
    "Scramble and restart Take the exam Answers are revealed when you submit. "
    "Previous question Next question Skip question Finish practice Switch to? Your answers will be cleared. "
    "choose check / next move Ctrl Enter Shortcuts True False "
    "Menu Back to menu Restart Quiz set sets Practise these? Your saved practice progress will be replaced. "
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,:;!?()[]%+−-–—·±×÷=<>/'\"’“”…✓✗←→↑↓"
)

HINTS = {
    "single": "Select one answer.",
    "truefalse": "Select one answer.",
    "multiple": "Select all that apply.",
    "numeric": "Enter a number.",
    "short": "Type your answer.",
    "open": "Write your answer.",
}

ICON_OK = (
    '<svg class="icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" fill="none" '
    'stroke="currentColor" stroke-width="1.6"/><path d="M6 10.4l2.6 2.6L14 7.6" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
ICON_BAD = (
    '<svg class="icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" fill="none" '
    'stroke="currentColor" stroke-width="1.6"/><path d="M7 7l6 6M13 7l-6 6" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round"/></svg>'
)
ICON_INFO = (
    '<svg class="icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" fill="none" '
    'stroke="currentColor" stroke-width="1.6"/><path d="M10 9v5M10 6.2v.1" fill="none" stroke="currentColor" '
    'stroke-width="1.9" stroke-linecap="round"/></svg>'
)
# Tab icon, embedded as a data URI so the file stays self-contained: the house
# navy (--primary in light mode) with a white check mark.
FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='7' fill='%232f3e5c'/%3E"
    "%3Cpath d='M9 16.5l4.5 4.5L23 11.5' fill='none' stroke='%23fff' stroke-width='3.2' "
    "stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E"
)
ICON_PREV = (
    '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M12.5 4.5L7 10l5.5 5.5" fill="none" stroke="currentColor" '
    'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
ICON_NEXT = (
    '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7.5 4.5L13 10l-5.5 5.5" fill="none" stroke="currentColor" '
    'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
ICON_SKIP = (
    '<svg class="icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" fill="none" '
    'stroke="currentColor" stroke-width="1.6" stroke-dasharray="2.4 2.2"/></svg>'
)


def _math(svgs: dict[tuple[str, bool], str], source: str, display: bool) -> str:
    svg = svgs[(source, display)]
    label = escape(source)
    if display:
        return f'<div class="math display" role="math" aria-label="{label}">{svg}</div>'
    return f'<span class="math" role="math" aria-label="{label}">{svg}</span>'


def _options(question: dict[str, Any], svgs: dict[tuple[str, bool], str]) -> str:
    qid = question["id"]
    kind = question["type"]
    if kind == "truefalse":
        options = [{"id": "true", "text": "True"}, {"id": "false", "text": "False"}]
    else:
        options = question["options"]
    input_type = "checkbox" if kind == "multiple" else "radio"
    rows = []
    for index, option in enumerate(options):
        parts = []
        if "text" in option:
            parts.append(escape(option["text"]))
        if "math" in option:
            parts.append(_math(svgs, option["math"], False))
        rows.append(
            f'<label class="option"><input type="{input_type}" name="{qid}" value="{escape(option["id"])}">'
            f'<span class="letter" aria-hidden="true">{LETTERS[index]}</span>'
            f'<span class="option-body">{" ".join(parts)}</span>'
            f'<span class="mark mark-ok">{ICON_OK}<span class="visually-hidden">Correct answer</span></span>'
            f'<span class="mark mark-bad">{ICON_BAD}<span class="visually-hidden">Incorrect</span></span></label>'
        )
    role = "group" if kind == "multiple" else "radiogroup"
    return f'<div class="options" role="{role}" aria-labelledby="p-{qid}">{"".join(rows)}</div>'


def _response(question: dict[str, Any], svgs: dict[tuple[str, bool], str]) -> str:
    qid = question["id"]
    kind = question["type"]
    if kind in model.CHOICE_TYPES or kind == "truefalse":
        return _options(question, svgs)
    if kind == "numeric":
        unit = question["answer"].get("unit")
        unit_html = f'<span class="unit">{escape(unit)}</span>' if unit else ""
        return (
            f'<div class="field short"><input type="text" inputmode="decimal" autocomplete="off" '
            f'name="{qid}" aria-labelledby="p-{qid}" placeholder="0.0">{unit_html}</div>'
        )
    if kind == "short":
        return (
            f'<div class="field"><input type="text" autocomplete="off" autocapitalize="off" spellcheck="false" '
            f'name="{qid}" aria-labelledby="p-{qid}" placeholder="Your answer"></div>'
        )
    return (
        f'<div class="field"><textarea name="{qid}" rows="5" aria-labelledby="p-{qid}" '
        f'placeholder="Write your answer"></textarea></div>'
    )


def _question(number: int, total: int, question: dict[str, Any], svgs, answer_text) -> str:
    qid = question["id"]
    kind = question["type"]
    pts = model.points(question)
    points = f"{pts:g} point{'' if pts == 1 else 's'}"
    if not model.scored(question):
        points += " · Self-marked"
    topic = f'<span class="tag">{escape(question["topic"])}</span>' if "topic" in question else ""
    body = [f'<p class="prompt" id="p-{qid}">{escape(question["prompt"])}</p>']
    if "equation" in question:
        body.append(_math(svgs, question["equation"], True))
    body.append(f'<p class="hint">{HINTS[kind]}</p>')

    if kind == "open":
        key = f'<p class="key"><strong>Model answer.</strong> {escape(answer_text(question))}</p>'
    elif kind in model.CHOICE_TYPES:
        # Letters follow the options as displayed, which change when scrambled.
        key = '<p class="key"><strong>Correct answer:</strong> <span class="key-letters"></span></p>'
    else:
        key = f'<p class="key"><strong>Correct answer:</strong> {escape(answer_text(question))}</p>'
    explain = [key]
    if "explanation" in question:
        explain.append(f'<p>{escape(question["explanation"])}</p>')
    if "explanationEquation" in question:
        explain.append(_math(svgs, question["explanationEquation"], True))
    if kind == "open":
        explain.append(
            '<div class="selfmark" role="group" aria-label="Mark your answer">'
            '<button type="button" class="btn btn-small" data-self="1">I got it</button>'
            '<button type="button" class="btn btn-small" data-self="0">I missed it</button></div>'
        )
    # Practice reveals single-choice and true/false on selection; the rest need a deliberate check.
    check = ""
    if kind not in ("single", "truefalse"):
        label = "Show model answer" if kind == "open" else "Check"
        check = f'<div class="actions"><button type="button" class="btn btn-primary check" disabled>{label}</button></div>'
    return (
        f'<section class="card question" id="q-{qid}" data-question="{qid}" aria-labelledby="h-{qid}">'
        f'<div class="q-head"><h2 id="h-{qid}" tabindex="-1">Question <span class="q-num">{number}</span> '
        f'<span class="of">of <span class="q-total">{total}</span></span></h2>'
        f'<span class="pill">{points}</span></div>{topic}'
        f'{"".join(body)}{_response(question, svgs)}{check}'
        f'<div class="feedback" hidden>'
        f'<p class="feedback-title"><span class="fb-icon"></span><span class="fb-text"></span></p>'
        f'{"".join(explain)}</div>'
        f"</section>"
    )


def _payload(quiz: model.Quiz) -> str:
    questions = []
    for question in quiz.questions:
        item = {
            "id": question["id"],
            "type": question["type"],
            "points": model.points(question),
            "scored": model.scored(question),
        }
        if question["type"] == "truefalse":
            item["answer"] = "true" if question["answer"] else "false"
        elif question["type"] != "open":
            item["answer"] = question["answer"]
        questions.append(item)
    data = {
        "id": quiz.id,
        "passMark": quiz.settings.get("passMark"),
        "questions": questions,
    }
    if quiz.settings.get("home"):
        # Saved progress is only restored into the same version of the quiz.
        canonical = json.dumps(quiz.data, sort_keys=True, ensure_ascii=False)
        data["save"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return json.dumps(data, sort_keys=True, ensure_ascii=False).replace("</", "<\\/")


STYLE = """
:root{
  --bg:#f5f6f8;--surface:#ffffff;--text:#14171c;--muted:#5b6270;--subtle:#8a909c;--border:#dde1e7;--border-strong:#b9bfc9;
  --primary:#2f3e5c;--primary-hover:#24304a;--primary-soft:#eef1f6;--on-primary:#ffffff;
  --success:#1d6b45;--success-soft:#ecf6f0;--danger:#a3362a;--danger-soft:#fbeeec;--info-soft:#eef1f6;
  --radius:10px;--radius-sm:7px;--shadow:0 1px 2px rgba(20,23,28,.05);color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#101318;--surface:#181c23;--text:#e8eaee;--muted:#a3a9b5;--subtle:#7d8491;--border:#2b313b;--border-strong:#454d5a;
  --primary:#9fb0d0;--primary-hover:#b6c4de;--primary-soft:#1f2735;--on-primary:#101318;
  --success:#7fcca2;--success-soft:#14261d;--danger:#f0998d;--danger-soft:#2d1a18;--info-soft:#1f2735;--shadow:none;color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#101318;--surface:#181c23;--text:#e8eaee;--muted:#a3a9b5;--subtle:#7d8491;--border:#2b313b;--border-strong:#454d5a;
  --primary:#9fb0d0;--primary-hover:#b6c4de;--primary-soft:#1f2735;--on-primary:#101318;
  --success:#7fcca2;--success-soft:#14261d;--danger:#f0998d;--danger-soft:#2d1a18;--info-soft:#1f2735;--shadow:none;color-scheme:dark}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{-webkit-text-size-adjust:100%;scroll-padding-top:4.5rem}
body{margin:0;background:var(--bg);color:var(--text);font-family:'Bookify Spectral',Georgia,'Times New Roman',serif;font-size:1.0625rem;line-height:1.55}
button{font:inherit}
/* Top bar */
.topbar{position:sticky;top:0;z-index:5;background:var(--surface);border-bottom:1px solid var(--border)}
.topbar-inner{max-width:44rem;margin:0 auto;padding:.6rem 1rem;display:flex;align-items:center;gap:.75rem;min-height:3.1rem}
.topbar-title{font-weight:600;font-size:.95rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1}
.tabs{display:inline-flex;padding:3px;gap:2px;background:var(--bg);border:1px solid var(--border);border-radius:999px}
.tab{border:0;background:none;color:var(--muted);font-size:.9rem;font-weight:600;padding:.3rem .95rem;border-radius:999px;cursor:pointer;min-height:2rem}
.tab:hover{color:var(--text)}
.tab[aria-selected="true"]{background:var(--surface);color:var(--primary);box-shadow:0 1px 2px rgba(20,23,28,.12)}
.tab:focus-visible{outline:2px solid var(--primary);outline-offset:1px}
.progress-label{font-size:.85rem;color:var(--muted);white-space:nowrap}
.bar{height:3px;background:var(--border)}
.bar span{display:block;height:100%;width:0;background:var(--primary);transition:width .2s ease}
main{max-width:44rem;margin:0 auto;padding:1.5rem 1rem 3rem;display:grid;gap:1rem}
#deck{display:grid;gap:1rem}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:1.5rem;box-shadow:var(--shadow)}
/* Start screen */
.intro .eyebrow{margin:0 0 .35rem;font-size:.8rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--primary)}
.intro h1{margin:0;font-size:2rem;font-weight:500;line-height:1.2}
.intro .subtitle{margin:.35rem 0 0;color:var(--muted);font-size:1.1rem}
.intro .instructions{margin:1rem 0 0}
.facts{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0 0;padding:0;list-style:none}
.facts li{font-size:.85rem;color:var(--muted);border:1px solid var(--border);border-radius:999px;padding:.15rem .7rem}
.exam-note{margin:1rem 0 0;padding:.6rem .8rem;border-radius:var(--radius-sm);background:var(--info-soft);color:var(--muted);font-size:.92rem}
body:not([data-mode="exam"]) .exam-note{display:none}
body[data-mode="practice"] .intro{display:none}
.home,.btn.home-btn{text-decoration:none}
.home{font-size:.9rem;font-weight:600;color:var(--primary);white-space:nowrap;padding:.3rem 0}
.home:hover{text-decoration:underline}
.home:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
/* Question cards */
.q-head{display:flex;justify-content:space-between;align-items:baseline;gap:1rem;margin-bottom:.6rem}
.q-head h2{margin:0;font-size:.85rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--primary)}
.q-head h2:focus{outline:0}
.q-head .of{color:var(--subtle);font-weight:400}
.pill{font-size:.8rem;color:var(--muted);background:var(--bg);border:1px solid var(--border);border-radius:999px;padding:.1rem .6rem;white-space:nowrap}
.tag{display:inline-block;font-size:.8rem;color:var(--muted);margin:0 0 .5rem}
.prompt{margin:0;font-size:1.15rem;font-weight:500;line-height:1.45}
.hint{margin:.35rem 0 .9rem;font-size:.88rem;color:var(--muted);font-style:italic}
.math{display:inline-block;vertical-align:middle;color:var(--text)}
.math svg{display:block;height:auto;max-width:100%}
.math.display{display:block;margin:.8rem 0 .2rem;text-align:center;overflow-x:auto}
.math.display svg{display:inline-block}
.options{display:grid;gap:.5rem}
.option{display:flex;align-items:center;gap:.75rem;min-height:3rem;padding:.6rem .85rem;border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--surface);cursor:pointer;transition:border-color .12s,background-color .12s}
.option:hover{border-color:var(--border-strong);background:var(--bg)}
.option input{flex:none;width:1.1rem;height:1.1rem;margin:0;accent-color:var(--primary);cursor:pointer}
.option:has(input:checked){border-color:var(--primary);background:var(--primary-soft)}
.option:has(input:focus-visible){outline:2px solid var(--primary);outline-offset:2px}
.letter{flex:none;font-weight:600;color:var(--muted);min-width:1.1ch}
.option-body{flex:1}
.mark{display:none;flex:none;margin-left:auto}
.icon{width:1.25rem;height:1.25rem;display:block}
.locked .option{cursor:default}
.locked .option:hover{border-color:var(--border)}
.locked .option:not(.is-correct):not(.is-wrong){opacity:.7}
.locked .option.is-correct{border-color:var(--success);background:var(--success-soft)}
.locked .option.is-correct .mark-ok{display:block;color:var(--success)}
.locked .option.is-wrong{border-color:var(--danger);background:var(--danger-soft)}
.locked .option.is-wrong .mark-bad{display:block;color:var(--danger)}
.field{display:flex;align-items:center;gap:.6rem}
.field input,.field textarea{font:inherit;color:var(--text);background:var(--surface);border:1px solid var(--border-strong);border-radius:var(--radius-sm);padding:.6rem .8rem;width:100%}
.field input{height:3rem}
.field.short input{max-width:12rem}
.field textarea{min-height:8rem;resize:vertical;line-height:1.5}
.field input:focus,.field textarea:focus{outline:2px solid var(--primary);outline-offset:1px;border-color:var(--primary)}
.field input::placeholder,.field textarea::placeholder{color:var(--subtle)}
.field input:disabled,.field textarea:disabled{opacity:1;color:var(--text);-webkit-text-fill-color:var(--text)}
.field input:disabled::placeholder,.field textarea:disabled::placeholder{color:transparent;-webkit-text-fill-color:transparent}
.field.is-correct input{border-color:var(--success);background:var(--success-soft)}
.field.is-wrong input{border-color:var(--danger);background:var(--danger-soft)}
.unit{color:var(--muted)}
.actions{display:flex;gap:.75rem;margin-top:1.1rem;flex-wrap:wrap;align-items:center}
.btn{font-size:.95rem;font-weight:600;min-height:2.6rem;padding:.45rem 1.15rem;border-radius:var(--radius-sm);border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:.4rem}
.btn:hover{background:var(--bg)}
.btn:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
.btn-primary{background:var(--primary);border-color:var(--primary);color:var(--on-primary)}
.btn-primary:hover{background:var(--primary-hover);border-color:var(--primary-hover)}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn-primary:disabled:hover{background:var(--primary)}
.btn-small{min-height:2.2rem;padding:.3rem .85rem;font-size:.88rem}
.btn.chosen{border-color:var(--primary);background:var(--primary-soft);opacity:1}
.locked .check{display:none}
body[data-mode="exam"] .question .actions{display:none}
.feedback{margin-top:1rem;padding:.9rem 1rem;border-radius:var(--radius-sm);border:1px solid var(--border);border-left-width:4px;background:var(--info-soft)}
.feedback p{margin:.3rem 0}
.feedback-title{display:flex;align-items:center;gap:.5rem;font-weight:600;margin-top:0!important}
.feedback.good{border-color:var(--success);background:var(--success-soft)}
.feedback.good .feedback-title{color:var(--success)}
.feedback p:not(.feedback-title){color:var(--text)}
.feedback.bad{border-color:var(--danger);background:var(--danger-soft)}
.feedback.bad .feedback-title{color:var(--danger)}
.feedback.info{border-color:var(--primary)}
.feedback.info .feedback-title{color:var(--primary)}
.feedback.good .key{display:none}
.selfmark{display:flex;gap:.5rem;margin-top:.75rem;flex-wrap:wrap}
body[data-mode="exam"] .selfmark{display:none}
/* Practice: one card at a time */
body[data-mode="practice"] .question:not(.current){display:none}
.practice-bar{display:flex;align-items:center;gap:.75rem;margin-bottom:-.25rem}
.practice-bar .tally{font-size:.9rem;color:var(--muted);margin-right:auto}
body[data-finished] .practice-bar,body[data-finished] .shortcuts{display:none!important}
/* Previous / next: a tight icon pair at the foot of the current card. */
.practice-nav{display:flex;justify-content:flex-end;align-items:center;gap:.4rem;margin-top:1.25rem;padding-top:1rem;border-top:1px solid var(--border)}
.icon-btn{width:2.75rem;height:2.75rem;padding:0}
.icon-btn svg{width:1.25rem;height:1.25rem;display:block}
body:not([data-mode="practice"]) .practice-nav{display:none}
.shortcuts{font-size:.8rem;color:var(--subtle);text-align:center}
kbd{font-family:inherit;font-size:.78rem;border:1px solid var(--border-strong);border-bottom-width:2px;border-radius:4px;padding:0 .3rem;background:var(--surface);color:var(--muted)}
@media (hover:none){.shortcuts{display:none}}
body:not([data-mode="practice"]) .practice-only{display:none!important}
body:not([data-mode="exam"]) .exam-only{display:none!important}
.toast{position:fixed;left:50%;bottom:1.5rem;transform:translateX(-50%);background:var(--text);color:var(--surface);padding:.5rem 1rem;border-radius:999px;font-size:.9rem;z-index:10;box-shadow:0 4px 16px rgba(0,0,0,.18)}
/* End screens */
.submit-card{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap}
.submit-card p{margin:0;color:var(--muted)}
.results h2,.summary h2{margin:0 0 .25rem;font-size:.85rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--primary)}
.score{margin:0;font-size:1.25rem;font-weight:600}
.score:focus{outline:0}
.badge{display:inline-block;margin-top:.6rem;font-size:.85rem;font-weight:600;border-radius:999px;padding:.15rem .75rem;border:1px solid currentColor}
.badge.pass{color:var(--success);background:var(--success-soft)}
.badge.fail{color:var(--danger);background:var(--danger-soft)}
.review{list-style:none;margin:1.1rem 0 0;padding:0;border-top:1px solid var(--border)}
.review li{border-bottom:1px solid var(--border)}
.review a,.review button{display:flex;width:100%;align-items:center;gap:.6rem;padding:.6rem 0;color:var(--text);text-decoration:none;background:none;border:0;text-align:left;cursor:pointer}
.review a:hover .r-name,.review button:hover .r-name{text-decoration:underline}
.review .r-name{flex:1}
.review .r-pts{color:var(--muted);font-size:.9rem}
.ok{color:var(--success)}.bad{color:var(--danger)}.na{color:var(--subtle)}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (max-width:30rem){
  .card{padding:1.15rem}.intro h1{font-size:1.65rem}.prompt{font-size:1.08rem}
  .topbar-title{display:none}.topbar-inner{justify-content:space-between}
}
@media (prefers-reduced-motion:reduce){.bar span{transition:none}}
@media print{body{background:#fff}.home,.topbar,.actions,.submit-card,.results,.practice-nav,.practice-only,.selfmark{display:none!important}
  .question{display:block!important}.card{box-shadow:none;break-inside:avoid}}
"""

SCRIPT = r"""
(function(global){
  function norm(s){ return String(s || '').normalize('NFKC').trim().toLowerCase().replace(/\s+/g, ' '); }

  // Pure grading: q from the payload, response = {values: [...], text: '...'}.
  // Returns true / false, or null for a self-marked question.
  function grade(q, response){
    if (!q.scored) return null;
    var values = response.values || [];
    if (q.type === 'single' || q.type === 'truefalse') return values.length === 1 && values[0] === q.answer;
    if (q.type === 'multiple') {
      var v = values.slice().sort(), a = q.answer.slice().sort();
      return v.length === a.length && v.every(function(x, i){ return x === a[i]; });
    }
    if (q.type === 'numeric') {
      var raw = norm(response.text).replace(/\u2212/g, '-').replace(/\s/g, '').replace(',', '.');
      if (!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/.test(raw)) return false;
      var x = parseFloat(raw), target = q.answer.value, tol = q.answer.tolerance || 0;
      return Math.abs(x - target) <= tol + 1e-9 * Math.max(1, Math.abs(target));
    }
    if (q.type === 'short') { var t = norm(response.text); return q.answer.some(function(s){ return norm(s) === t; }); }
    return null;
  }

  function fmt(n){ return String(Math.round(n * 100) / 100); }

  // Score a set of responses keyed by question id.
  function score(data, responses){
    var got = 0, total = 0, results = {};
    data.questions.forEach(function(q){
      var ok = grade(q, responses[q.id] || {});
      results[q.id] = ok;
      if (q.scored) { total += q.points; if (ok) got += q.points; }
    });
    var pct = total ? got / total : 0;
    var passed = typeof data.passMark === 'number' ? pct >= data.passMark : null;
    var line = 'Your score: ' + fmt(got) + ' of ' + fmt(total) + ' points (' + Math.round(pct * 100) + '%)';
    return {got: got, total: total, pct: pct, passed: passed, line: line, results: results};
  }

  global.BookifyQuiz = {grade: grade, score: score};
  if (typeof document === 'undefined' || !document.getElementById('quiz-data')) return;

  // ---- Page ----------------------------------------------------------------
  var data = JSON.parse(document.getElementById('quiz-data').textContent);
  var byId = {}; data.questions.forEach(function(q){ byId[q.id] = q; });
  var LETTERS = 'ABCDEFGH';
  var $ = function(sel, root){ return (root || document).querySelector(sel); };
  var $$ = function(sel, root){ return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  var body = document.body;
  var deck = $('#deck');
  var cards = {}; $$('.question').forEach(function(c){ cards[c.dataset.question] = c; });
  var originalOrder = data.questions.map(function(q){ return q.id; });
  var originalOptions = {};
  originalOrder.forEach(function(id){ originalOptions[id] = $$('.option', cards[id]); });
  var ICON = {ok: $('#icon-ok').innerHTML, bad: $('#icon-bad').innerHTML, info: $('#icon-info').innerHTML, skip: $('#icon-skip').innerHTML};
  var announcer = $('#announcer');

  var state = {mode: 'practice', order: originalOrder.slice(), index: 0, results: {}, finished: false, submitted: false};

  function controls(card){ return $$('input,textarea', card); }
  function response(card){
    var values = [], text = '';
    controls(card).forEach(function(c){
      if (c.type === 'radio' || c.type === 'checkbox') { if (c.checked) values.push(c.value); }
      else text = c.value;
    });
    return {values: values, text: text};
  }
  function answered(card){ var r = response(card); return r.values.length > 0 || norm(r.text) !== ''; }
  function isLocked(card){ return card.classList.contains('locked'); }
  function say(text){ announcer.textContent = ''; setTimeout(function(){ announcer.textContent = text; }, 30); }
  var toastTimer;
  function toast(text){
    var t = $('#toast'); t.textContent = text; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(function(){ t.hidden = true; }, 1600);
  }

  function relabel(card){
    $$('.option', card).forEach(function(label, i){ $('.letter', label).textContent = LETTERS[i]; });
  }
  function keyLetters(card, q){
    var key = [].concat(q.answer), out = [];
    $$('.option', card).forEach(function(label, i){ if (key.indexOf($('input', label).value) >= 0) out.push(LETTERS[i]); });
    return out.join(', ');
  }

  function resetCard(card){
    controls(card).forEach(function(c){ c.disabled = false; if (c.type === 'radio' || c.type === 'checkbox') c.checked = false; else c.value = ''; });
    card.classList.remove('locked');
    $$('.option', card).forEach(function(l){ l.classList.remove('is-correct', 'is-wrong'); });
    var f = $('.field', card); if (f) f.classList.remove('is-correct', 'is-wrong');
    $('.feedback', card).hidden = true;
    $$('.selfmark button', card).forEach(function(b){ b.disabled = false; b.classList.remove('chosen'); });
    var check = $('.check', card); if (check) check.disabled = true;
  }

  // Reveal one question: lock it, mark the options, show the explanation.
  function reveal(card){
    var q = byId[card.dataset.question];
    var ok = grade(q, response(card));
    var fb = $('.feedback', card);
    fb.classList.remove('good', 'bad', 'info');
    var title, icon;
    if (ok === null) { fb.classList.add('info'); title = 'Compare your answer with the model answer.'; icon = ICON.info; }
    else if (ok) { fb.classList.add('good'); title = 'Correct'; icon = ICON.ok; }
    else { fb.classList.add('bad'); title = answered(card) ? 'Incorrect' : 'Not answered'; icon = ICON.bad; }
    $('.fb-text', fb).textContent = title; $('.fb-icon', fb).innerHTML = icon;
    var letters = $('.key-letters', fb);
    if (letters) letters.textContent = keyLetters(card, q);
    if (q.type === 'single' || q.type === 'multiple' || q.type === 'truefalse') {
      var key = [].concat(q.answer);
      $$('.option', card).forEach(function(label){
        var input = $('input', label), right = key.indexOf(input.value) >= 0;
        label.classList.toggle('is-correct', right);
        label.classList.toggle('is-wrong', input.checked && !right);
      });
    } else if (q.type !== 'open') {
      var field = $('.field', card);
      field.classList.toggle('is-correct', ok === true);
      field.classList.toggle('is-wrong', ok === false && answered(card));
    }
    card.classList.add('locked');
    controls(card).forEach(function(c){ c.disabled = true; });
    fb.hidden = false;
    return ok;
  }

  function setMode(mode){
    state.mode = mode;
    body.dataset.mode = mode;
    $$('.tab').forEach(function(t){
      var on = t.dataset.tab === mode;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
    });
  }

  function inProgress(){
    if (state.mode === 'exam') return !state.submitted && originalOrder.some(function(id){ return answered(cards[id]); });
    if (state.mode === 'practice') return !storage && !state.finished && Object.keys(state.results).length > 0;
    return false;
  }

  function restoreOriginal(){
    originalOrder.forEach(function(id){
      deck.appendChild(cards[id]);
      var options = $('.options', cards[id]);
      if (options && byId[id].type !== 'truefalse') originalOptions[id].forEach(function(l){ options.appendChild(l); });
      relabel(cards[id]);
    });
  }
  function resetAll(){
    originalOrder.forEach(function(id){ resetCard(cards[id]); cards[id].classList.remove('current'); });
    state.results = {}; state.finished = false; state.submitted = false; state.index = 0;
    delete body.dataset.finished;
    $('.results').hidden = true; $('.summary').hidden = true; $('.submit-card').hidden = false;
  }
  function numberCards(order){
    order.forEach(function(id, i){
      $('.q-num', cards[id]).textContent = i + 1;
      $('.q-total', cards[id]).textContent = order.length;
    });
  }

  // ---- Saved progress (quiz sets only) ------------------------------------
  var saveKey = 'bookify-quiz:' + data.id, storage = null, restoring = false;
  try { if (data.save) { storage = global.localStorage; storage.getItem(saveKey); } } catch (e) { storage = null; }

  function readSaved(){
    if (!storage) return null;
    try {
      var s = JSON.parse(storage.getItem(saveKey));
      var ok = s && s.save === data.save && s.order.length && s.order.every(function(id){ return cards[id]; });
      return ok ? s : null;
    } catch (e) { return null; }
  }
  function writeSaved(){
    if (!storage || restoring || state.mode !== 'practice') return;
    var answers = {}, options = {};
    state.order.forEach(function(id){
      var card = cards[id];
      if (!answered(card) && !isLocked(card)) return;
      var r = response(card), chosen = $('.selfmark button.chosen', card);
      answers[id] = {values: r.values, text: r.text, locked: isLocked(card), self: chosen ? chosen.dataset.self : null};
    });
    originalOrder.forEach(function(id){
      if (byId[id].type === 'single' || byId[id].type === 'multiple')
        options[id] = $$('.option input', cards[id]).map(function(i){ return i.value; });
    });
    try {
      storage.setItem(saveKey, JSON.stringify({save: data.save, order: state.order, index: state.index,
        finished: state.finished, results: state.results, answers: answers, options: options}));
    } catch (e) { storage = null; }  // full or blocked: fall back to warning before leaving
  }
  function clearSaved(){ if (storage) try { storage.removeItem(saveKey); } catch (e) {} }
  function markSelf(card, value){
    $$('.selfmark button', card).forEach(function(b){ b.disabled = true; b.classList.toggle('chosen', b.dataset.self === value); });
  }
  function restore(saved){
    restoring = true;
    state.order = saved.order; state.results = saved.results;
    saved.order.forEach(function(id){ deck.appendChild(cards[id]); });
    Object.keys(saved.options).forEach(function(id){
      var box = $('.options', cards[id]);
      saved.options[id].forEach(function(value){
        originalOptions[id].forEach(function(l){ if ($('input', l).value === value) box.appendChild(l); });
      });
      relabel(cards[id]);
    });
    Object.keys(saved.answers).forEach(function(id){
      var card = cards[id], a = saved.answers[id];
      controls(card).forEach(function(c){
        if (c.type === 'radio' || c.type === 'checkbox') c.checked = a.values.indexOf(c.value) >= 0;
        else c.value = a.text;
      });
      if (a.locked) reveal(card);
      if (a.self !== null) markSelf(card, a.self);
    });
    numberCards(state.order);
    state.index = saved.index;
    restoring = false;
    if (saved.finished) finishPractice(); else show(saved.index, false);
  }

  // ---- Progress ------------------------------------------------------------
  function progress(){
    var label = $('.progress-label'), bar = $('.bar span');
    if (state.mode === 'exam') {
      var done = originalOrder.filter(function(id){ return answered(cards[id]); }).length;
      label.textContent = done + ' of ' + originalOrder.length + ' answered';
      bar.style.width = (100 * done / originalOrder.length) + '%';
      $('.submit-card p').textContent = done + ' of ' + originalOrder.length + ' questions answered';
    } else if (state.mode === 'practice') {
      var seen = Object.keys(state.results).filter(function(id){ return state.order.indexOf(id) >= 0; }).length;
      label.textContent = (state.finished ? state.order.length : state.index + 1) + ' of ' + state.order.length;
      bar.style.width = (100 * seen / state.order.length) + '%';
      var right = 0, wrong = 0;
      state.order.forEach(function(id){ if (state.results[id] === true) right++; else if (state.results[id] === false) wrong++; });
      $('.tally').textContent = right + ' correct · ' + wrong + ' wrong';
    }
    originalOrder.forEach(function(id){
      var check = $('.check', cards[id]);
      if (check) check.disabled = isLocked(cards[id]) || !answered(cards[id]);
    });
    writeSaved();
  }

  // ---- Practice ------------------------------------------------------------
  function current(){ return cards[state.order[state.index]]; }
  function show(index, focus){
    state.index = Math.max(0, Math.min(index, state.order.length - 1));
    state.finished = false; delete body.dataset.finished;
    originalOrder.forEach(function(id){ cards[id].classList.remove('current'); });
    var card = current();
    card.classList.add('current');
    $('.summary').hidden = true; deck.hidden = false;
    card.appendChild($('.practice-nav'));
    updateNav();
    progress();
    if (focus !== false) {
      // Type straight into a text answer on desktop; on touch, opening the keyboard uninvited is worse.
      var field = !isLocked(card) && $('input[type=text],textarea', card);
      if (field && window.matchMedia && matchMedia('(hover: hover)').matches) field.focus({preventScroll: true});
      else $('h2', card).focus({preventScroll: true});
    }
    window.scrollTo(0, 0);
  }
  function updateNav(){
    var card = current();
    $('#prev').disabled = state.index === 0;
    var next = $('#next'), last = state.index === state.order.length - 1;
    var label = last ? 'Finish practice' : isLocked(card) ? 'Next question' : 'Skip question';
    next.setAttribute('aria-label', label);
    next.title = label + ' (\u2192)';
    next.classList.toggle('btn-primary', isLocked(card));
  }
  function record(card, ok){
    state.results[card.dataset.question] = ok;
    updateNav(); progress();
  }
  function practiceReveal(card){
    if (isLocked(card)) return;
    var q = byId[card.dataset.question];
    var ok = reveal(card);
    if (ok === null) { say('Model answer shown. Mark whether you got it.'); }
    else {
      record(card, ok);
      say(ok ? 'Correct.' : 'Incorrect. ' + ($('.key', card).textContent || ''));
    }
    if (q.type === 'open') { var b = $('.selfmark button', card); if (b) b.focus(); }
    else $('#next').focus({preventScroll: true});
    updateNav();
    writeSaved();
  }
  function next(){
    if (state.index < state.order.length - 1) show(state.index + 1);
    else finishPractice();
  }
  function prev(){ if (state.index > 0) show(state.index - 1); }

  function shuffle(list){
    for (var i = list.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = list[i]; list[i] = list[j]; list[j] = t; }
    return list;
  }
  function scramble(){
    if (Object.keys(state.results).length && !state.finished && !confirm('Scramble and start again? Your answers so far will be cleared.')) return;
    resetAll();
    state.order = shuffle(originalOrder.slice());
    state.order.forEach(function(id){
      deck.appendChild(cards[id]);
      var options = $('.options', cards[id]);
      if (options && byId[id].type !== 'truefalse') shuffle($$('.option', options)).forEach(function(l){ options.appendChild(l); });
      relabel(cards[id]);
    });
    numberCards(state.order);
    show(0);
    toast('Shuffled');
  }

  function finishPractice(){
    state.finished = true; body.dataset.finished = '';
    deck.hidden = true;
    var right = 0, wrong = 0, skipped = 0, list = $('.summary .review');
    list.innerHTML = '';
    state.order.forEach(function(id, i){
      var r = state.results[id];
      if (r === true) right++; else if (r === false) wrong++; else skipped++;
      var li = document.createElement('li');
      var btn = document.createElement('button'); btn.type = 'button';
      var mark = document.createElement('span');
      mark.className = r === true ? 'ok' : r === false ? 'bad' : 'na';
      mark.innerHTML = r === true ? ICON.ok : r === false ? ICON.bad : ICON.skip;
      var name = document.createElement('span'); name.className = 'r-name'; name.textContent = 'Question ' + (i + 1);
      var pts = document.createElement('span'); pts.className = 'r-pts';
      pts.textContent = r === true ? 'Correct' : r === false ? 'Incorrect' : 'Skipped';
      btn.appendChild(mark); btn.appendChild(name); btn.appendChild(pts);
      btn.addEventListener('click', function(){ show(i); });
      li.appendChild(btn); list.appendChild(li);
    });
    var missed = state.order.filter(function(id){ return state.results[id] !== true; });
    $('.summary .score').textContent = right + ' of ' + state.order.length + ' correct';
    var detail = [];
    if (wrong) detail.push(wrong + ' wrong');
    if (skipped) detail.push(skipped + ' skipped');
    $('.summary .detail').textContent = detail.join(' · ');
    var again = $('#practise-missed');
    again.hidden = missed.length === 0;
    again.textContent = 'Practise missed (' + missed.length + ')';
    $('.summary').hidden = false;
    progress();
    $('.summary .score').focus({preventScroll: true});
    window.scrollTo(0, 0);
  }
  function practiseMissed(){
    var missed = state.order.filter(function(id){ return state.results[id] !== true; });
    missed.forEach(function(id){ resetCard(cards[id]); delete state.results[id]; });
    practiseSet(missed);
  }
  function practiseSet(ids){
    state.results = {};
    state.finished = false;
    state.order = ids;
    state.order.forEach(function(id){ deck.appendChild(cards[id]); });
    numberCards(state.order);
    show(0);
  }

  function restart(){
    if (Object.keys(state.results).length && !state.finished && !confirm('Restart this set? Your answers so far will be cleared.')) return;
    clearSaved();
    start('practice');
  }

  // ---- Exam ----------------------------------------------------------------
  var examMissed = [];
  function practiseExamMissed(){
    var saved = readSaved();
    if (saved && !saved.finished && Object.keys(saved.results).length &&
        !confirm('Practise these? Your saved practice progress will be replaced.')) return;
    var ids = examMissed.slice();
    clearSaved();
    start('practice');
    practiseSet(ids);
  }
  function submitExam(){
    var unanswered = originalOrder.filter(function(id){ return !answered(cards[id]); }).length;
    if (unanswered && !confirm(unanswered + ' unanswered question' + (unanswered === 1 ? '' : 's') + '. Submit anyway?')) return;
    var responses = {};
    originalOrder.forEach(function(id){ responses[id] = response(cards[id]); reveal(cards[id]); });
    var result = score(data, responses);
    state.submitted = true;
    examMissed = originalOrder.filter(function(id){ return result.results[id] === false; });
    $('#exam-missed').hidden = examMissed.length === 0;
    $('#exam-missed').textContent = 'Practise missed (' + examMissed.length + ')';
    var card = $('.results');
    $('.score', card).textContent = result.line;
    var badge = $('.badge', card);
    if (result.passed === null) badge.hidden = true;
    else { badge.hidden = false; badge.className = 'badge ' + (result.passed ? 'pass' : 'fail'); badge.textContent = result.passed ? 'Passed' : 'Not passed yet'; }
    $$('.review li', card).forEach(function(li){
      var q = byId[li.dataset.question], ok = result.results[q.id];
      var mark = $('.r-mark', li);
      mark.className = 'r-mark ' + (ok === null ? 'na' : ok ? 'ok' : 'bad');
      mark.innerHTML = ok === null ? ICON.info : ok ? ICON.ok : ICON.bad;
      $('.r-pts', li).textContent = ok === null ? 'Self-marked' : fmt(ok ? q.points : 0) + ' / ' + fmt(q.points);
    });
    card.hidden = false;
    $('.submit-card').hidden = true;
    window.scrollTo(0, 0);
    card.scrollIntoView({block: 'start'});
    $('.score', card).focus({preventScroll: true});
  }

  // ---- Mode switching --------------------------------------------------------
  function start(mode, focus){
    resetAll();
    restoreOriginal();
    state.order = originalOrder.slice();
    numberCards(state.order);
    setMode(mode);
    deck.hidden = false;
    var saved = mode === 'practice' ? readSaved() : null;
    if (saved) restore(saved);
    else if (mode === 'practice') show(0, focus);
    else { progress(); window.scrollTo(0, 0); }
  }
  function switchTo(mode){
    if (mode === state.mode) return;
    if (inProgress() && !confirm('Switch to ' + mode + '? Your ' + state.mode + ' answers will be cleared.')) return;
    start(mode, false);  // keep focus on the tab
  }

  // ---- Wiring ----------------------------------------------------------------
  $$('.tab').forEach(function(t){
    t.addEventListener('click', function(){ switchTo(t.dataset.tab); });
    // Tablist keyboard pattern: arrows move between the two tabs.
    t.addEventListener('keydown', function(e){
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault(); e.stopPropagation();
      var other = $$('.tab').filter(function(x){ return x !== t; })[0];
      other.focus(); switchTo(other.dataset.tab);
    });
  });
  $('#next').addEventListener('click', next);
  $('#prev').addEventListener('click', prev);
  $('#scramble').addEventListener('click', scramble);
  $('#submit').addEventListener('click', submitExam);
  $('#reset').addEventListener('click', function(){ start('exam'); });
  $('#practise-missed').addEventListener('click', practiseMissed);
  $('#exam-missed').addEventListener('click', practiseExamMissed);
  $('#restart').addEventListener('click', restart);
  $('#restart-scrambled').addEventListener('click', function(){ state.finished = true; scramble(); });
  $('#take-exam').addEventListener('click', function(){ start('exam'); });

  originalOrder.forEach(function(id){
    var card = cards[id], q = byId[id];
    var check = $('.check', card);
    if (check) check.addEventListener('click', function(){
      if (state.mode === 'practice') practiceReveal(card);
    });
    if (q.type === 'single' || q.type === 'truefalse') {
      $$('input', card).forEach(function(input){
        input.addEventListener('change', function(){ if (state.mode === 'practice' && input.checked) practiceReveal(card); });
      });
    }
    $$('.selfmark button', card).forEach(function(b){
      b.addEventListener('click', function(){
        if (state.mode !== 'practice') return;
        markSelf(card, b.dataset.self);
        record(card, b.dataset.self === '1');
        $('#next').focus({preventScroll: true});
      });
    });
  });
  document.addEventListener('input', progress);
  document.addEventListener('change', progress);

  // Keyboard: practice only. Arrow keys on an option move focus without
  // choosing, so moving through options never locks in an answer.
  document.addEventListener('keydown', function(e){
    if (state.mode !== 'practice' || state.finished || e.altKey || e.metaKey && e.key !== 'Enter' || e.ctrlKey && e.key !== 'Enter') return;
    var card = current(), t = e.target;
    var typing = t && (t.tagName === 'TEXTAREA' || (t.tagName === 'INPUT' && t.type === 'text'));
    if (e.key === 'Enter') {
      if (t && t.tagName === 'BUTTON') return;
      if (t && t.tagName === 'TEXTAREA' && !(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      if (isLocked(card)) next();
      else { var check = $('.check', card); if (check && !check.disabled) practiceReveal(card); }
      return;
    }
    if (typing) {
      // Arrows stay with the text cursor until it has nowhere left to go.
      if (e.shiftKey || t.selectionStart !== t.selectionEnd) return;
      if (e.key === 'ArrowLeft' && t.selectionStart === 0) { e.preventDefault(); prev(); }
      else if (e.key === 'ArrowRight' && t.selectionEnd === t.value.length) { e.preventDefault(); next(); }
      return;
    }
    if (t && t.tagName === 'INPUT' && (t.type === 'radio' || t.type === 'checkbox') && /^Arrow(Up|Down)$/.test(e.key)) {
      e.preventDefault();
      var inputs = $$('input', card), i = inputs.indexOf(t);
      var to = inputs[i + (e.key === 'ArrowDown' ? 1 : -1)];
      if (to) to.focus();
      return;
    }
    if (e.key === 'ArrowRight') { e.preventDefault(); next(); return; }
    if (e.key === 'ArrowLeft') { e.preventDefault(); prev(); return; }
    if (isLocked(card)) return;
    var k = e.key.length === 1 ? e.key.toUpperCase() : '';
    var pos = '12345678'.indexOf(k); if (pos < 0) pos = LETTERS.indexOf(k);
    if (pos >= 0 && k) {
      var input = $$('input', card)[pos];
      if (input && (input.type === 'radio' || input.type === 'checkbox')) { e.preventDefault(); input.focus(); input.click(); }
    }
  });

  window.addEventListener('beforeunload', function(e){ if (inProgress()) { e.preventDefault(); e.returnValue = ''; } });

  start('practice', false);
})(typeof globalThis !== 'undefined' ? globalThis : this);
"""


MENU_STYLE = """
.menu{list-style:none;margin:0;padding:0;display:grid;gap:.75rem}
.menu a{display:flex;align-items:center;gap:1rem;color:var(--text);text-decoration:none;padding:1.1rem 1.5rem}
.menu a:hover{border-color:var(--primary);background:var(--primary-soft)}
.menu a:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
.menu .m-body{flex:1;min-width:0;display:grid;gap:.15rem}
.menu strong{font-weight:600;font-size:1.1rem}
.menu .m-sub{color:var(--muted);font-size:.95rem}
.menu .m-count{font-size:.8rem;color:var(--subtle)}
.menu svg{flex:none;width:1.25rem;height:1.25rem;color:var(--primary)}
body[data-mode="menu"] .intro{display:block}
"""


def render_menu(quiz_set: model.QuizSet, font_css: str) -> str:
    """The front page of a quiz set, in the same type, colours and cards as the quizzes."""
    meta = quiz_set.metadata
    title = escape(meta["title"])
    total = sum(len(quiz.questions) for quiz in quiz_set.quizzes)
    intro = ['<p class="eyebrow">Quiz set</p>', f"<h1>{title}</h1>"]
    for key, cls in (("subtitle", "subtitle"), ("instructions", "instructions")):
        if key in meta:
            intro.append(f'<p class="{cls}">{escape(meta[key])}</p>')
    intro.append(f'<ul class="facts"><li>{len(quiz_set.quizzes)} sets</li><li>{total} questions</li></ul>')
    rows = []
    for quiz in quiz_set.quizzes:
        info = quiz.data["metadata"]
        sub_line = f'<span class="m-sub">{escape(info["subtitle"])}</span>' if "subtitle" in info else ""
        rows.append(
            f'<li><a class="card" href="{quiz.id}.html"><span class="m-body"><strong>{escape(info["title"])}</strong>'
            f'{sub_line}<span class="m-count">{len(quiz.questions)} questions</span></span>{ICON_NEXT}</a></li>'
        )
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{escape(meta.get("language", "en"))}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="generator" content="Bookify">'
        f'<link rel="icon" type="image/svg+xml" href="{FAVICON}">'
        f"<title>{title}</title><style>{font_css}\n{STYLE}{MENU_STYLE}</style></head>"
        f'<body data-mode="menu"><main><section class="card intro">{"".join(intro)}</section>'
        f'<nav aria-label="Quiz sets"><ul class="menu">{"".join(rows)}</ul></nav></main></body></html>\n'
    )


def render(
    quiz: model.Quiz,
    svgs: dict[tuple[str, bool], str],
    font_css: str,
    answer_text: Callable[[dict[str, Any]], str],
    heading: Callable[[int, dict[str, Any]], str],
) -> str:
    del heading  # the card header carries the number, the points pill the points
    meta = quiz.data["metadata"]
    lang = escape(meta.get("language", "en"))
    title = escape(meta["title"])
    count = len(quiz.questions)

    facts = [f"{count} question{'s' if count != 1 else ''}", f"{quiz.total_points():g} points"]
    if quiz.auto_points() != quiz.total_points():
        facts[-1] += f" ({quiz.auto_points():g} marked automatically)"
    if quiz.settings.get("passMark") is not None:
        facts.append(f"Pass mark {round(quiz.settings['passMark'] * 100)}%")

    home = quiz.settings.get("home")
    home_link = f'<a class="home" href="{escape(home)}">← Menu</a>' if home else ""
    home_button = f'<a class="btn home-btn" href="{escape(home)}">Back to menu</a>' if home else ""

    intro = [f'<p class="eyebrow">{escape(meta.get("author", "Quiz"))}</p>', f"<h1>{title}</h1>"]
    if "subtitle" in meta:
        intro.append(f'<p class="subtitle">{escape(meta["subtitle"])}</p>')
    if "instructions" in meta:
        intro.append(f'<p class="instructions">{escape(meta["instructions"])}</p>')
    intro.append('<ul class="facts">' + "".join(f"<li>{escape(fact)}</li>" for fact in facts) + "</ul>")
    intro.append('<p class="exam-note">Exam mode. Answers are revealed when you submit.</p>')

    questions = "".join(
        _question(number, count, question, svgs, answer_text) for number, question in enumerate(quiz.questions, start=1)
    )
    review = "".join(
        f'<li data-question="{q["id"]}"><a href="#q-{q["id"]}"><span class="r-mark"></span>'
        f'<span class="r-name">Question {n}</span><span class="r-pts"></span></a></li>'
        for n, q in enumerate(quiz.questions, start=1)
    )
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="generator" content="Bookify">'
        f'<link rel="icon" type="image/svg+xml" href="{FAVICON}">'
        f"<title>{title}</title><style>{font_css}\n{STYLE}</style></head>"
        '<body data-mode="practice">'
        f'<div class="topbar"><div class="topbar-inner">{home_link}<span class="topbar-title">{title}</span>'
        '<span class="progress-label"></span>'
        '<div class="tabs" role="tablist" aria-label="Mode">'
        '<button type="button" class="tab" role="tab" data-tab="practice" aria-selected="true">Practice</button>'
        '<button type="button" class="tab" role="tab" data-tab="exam" aria-selected="false" tabindex="-1">Exam</button>'
        "</div></div>"
        '<div class="bar" aria-hidden="true"><span></span></div></div>'
        f'<main><section class="card intro">{"".join(intro)}</section>'
        '<div class="practice-bar practice-only"><span class="tally" aria-live="polite"></span>'
        '<button type="button" class="btn btn-small" id="scramble" title="Shuffle the questions and options">Scramble</button>'
        '<button type="button" class="btn btn-small" id="restart" title="Clear answers and start again">Restart</button></div>'
        '<section class="card results exam-only" aria-labelledby="results-h" hidden><h2 id="results-h">Results</h2>'
        '<p class="score" tabindex="-1"></p><span class="badge" hidden></span>'
        f'<ul class="review">{review}</ul>'
        '<div class="actions"><button type="button" class="btn btn-primary" id="exam-missed">Practise missed</button>'
        f'<button type="button" id="reset" class="btn">Try again</button>{home_button}</div></section>'
        f'<div id="deck">{questions}</div>'
        '<nav class="practice-nav" aria-label="Question navigation">'
        f'<button type="button" class="btn icon-btn" id="prev" aria-label="Previous question" title="Previous question (←)">{ICON_PREV}</button>'
        f'<button type="button" class="btn icon-btn" id="next" aria-label="Skip question" title="Skip question (→)">{ICON_NEXT}</button></nav>'
        '<p class="shortcuts practice-only">Shortcuts: <kbd>1</kbd>–<kbd>8</kbd> choose · '
        '<kbd>Enter</kbd> check / next · <kbd>←</kbd> <kbd>→</kbd> move</p>'
        '<section class="card summary practice-only" aria-labelledby="summary-h" hidden>'
        '<h2 id="summary-h">Practice complete</h2><p class="score" tabindex="-1"></p><p class="detail na"></p>'
        '<ul class="review"></ul><div class="actions">'
        '<button type="button" class="btn btn-primary" id="practise-missed">Practise missed</button>'
        '<button type="button" class="btn" id="restart-scrambled">Scramble and restart</button>'
        f'<button type="button" class="btn" id="take-exam">Take the exam</button>{home_button}</div></section>'
        '<section class="card submit-card exam-only"><p></p>'
        '<button type="button" id="submit" class="btn btn-primary">Submit quiz</button></section>'

        "</main>"
        '<div class="toast" id="toast" role="status" hidden></div>'
        '<div class="visually-hidden" id="announcer" aria-live="assertive"></div>'
        f'<template id="icon-ok">{ICON_OK}</template><template id="icon-bad">{ICON_BAD}</template>'
        f'<template id="icon-info">{ICON_INFO}</template><template id="icon-skip">{ICON_SKIP}</template>'
        f'<script type="application/json" id="quiz-data">{_payload(quiz)}</script>'
        f"<script>{SCRIPT}</script></body></html>\n"
    )
