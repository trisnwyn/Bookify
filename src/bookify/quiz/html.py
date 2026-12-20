"""Render a quiz as one self-contained, offline, interactive HTML page.

Questions are real HTML (radio buttons, checkboxes, text fields), so the page
works with a keyboard and a screen reader and still reads when printed. A small
inline script checks answers and keeps the score; nothing is fetched or stored.
The answers ship inside the page, so it suits self-study and practice, not a
proctored exam.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any, Callable

from bookify.quiz import model

LETTERS = "ABCDEFGH"
# Every string the interface itself can show, so the font subset covers it.
UI_TEXT = (
    "Check answer Submit quiz Try again Show model answer Correct Not quite. Answer: "
    "Self-check: compare with the model answer. Your score points Pass Not yet passed "
    "Write your answer see the answer below Answered of questions marked automatically self-marked Model answer True False Your answer Type a number Pass mark "
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,:;!?()[]%+−-–—·±×÷=<>/'\"’“”…✓✗"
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
        input_type = "radio"
    else:
        options = question["options"]
        input_type = "radio" if kind == "single" else "checkbox"
    rows = []
    for index, option in enumerate(options):
        parts = []
        if "text" in option:
            parts.append(escape(option["text"]))
        if "math" in option:
            parts.append(_math(svgs, option["math"], False))
        rows.append(
            f'<label class="option"><input type="{input_type}" name="{qid}" value="{escape(option["id"])}">'
            f'<span class="letter">{LETTERS[index]}</span><span class="option-body">{" ".join(parts)}</span></label>'
        )
    hint = " (choose all that apply)" if kind == "multiple" else ""
    return f'<div class="options" role="group" aria-label="Options{hint}">{"".join(rows)}</div>'


def _response(question: dict[str, Any], svgs: dict[tuple[str, bool], str]) -> str:
    qid = question["id"]
    kind = question["type"]
    if kind in model.CHOICE_TYPES or kind == "truefalse":
        return _options(question, svgs)
    if kind == "numeric":
        unit = question["answer"].get("unit")
        unit_html = f'<span class="unit">{escape(unit)}</span>' if unit else ""
        return (
            f'<label class="field short"><span class="visually-hidden">Your answer</span>'
            f'<input type="text" inputmode="decimal" autocomplete="off" name="{qid}" placeholder="Type a number">{unit_html}</label>'
        )
    if kind == "short":
        return (
            f'<label class="field short"><span class="visually-hidden">Your answer</span>'
            f'<input type="text" autocomplete="off" name="{qid}" placeholder="Your answer"></label>'
        )
    return f'<label class="field wide"><span class="visually-hidden">Your answer</span><textarea name="{qid}" rows="5" placeholder="Write your answer"></textarea></label>'


def _question(number: int, question: dict[str, Any], svgs, answer_text, heading) -> str:
    qid = question["id"]
    body = [f'<p class="prompt">{escape(question["prompt"])}</p>']
    if "equation" in question:
        body.append(_math(svgs, question["equation"], True))
    if question["type"] == "open":
        explain = [f'<p><span class="answer">Model answer:</span> {escape(answer_text(question))}</p>']
    else:
        explain = [f'<p class="answer">{escape(answer_text(question))}</p>']
    if "explanation" in question:
        explain.append(f'<p>{escape(question["explanation"])}</p>')
    if "explanationEquation" in question:
        explain.append(_math(svgs, question["explanationEquation"], True))
    button = "Show model answer" if question["type"] == "open" else "Check answer"
    topic = f'<span class="topic">{escape(question["topic"])}</span>' if "topic" in question else ""
    return (
        f'<section class="question" id="q-{qid}" data-question="{qid}" aria-labelledby="h-{qid}">'
        f'<h2 id="h-{qid}">{escape(heading(number, question))}{topic}</h2>'
        f'{"".join(body)}{_response(question, svgs)}'
        f'<div class="actions"><button type="button" class="check">{button}</button>'
        f'<span class="verdict" aria-live="polite"></span></div>'
        f'<div class="explain" hidden>{"".join(explain)}</div>'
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
    data = {"feedback": quiz.settings["feedback"], "passMark": quiz.settings.get("passMark"), "questions": questions}
    return json.dumps(data, sort_keys=True, ensure_ascii=False).replace("</", "<\\/")


STYLE = """
/* Bookify house style on screen: the tokens of typst/theme.typ (ink, greys,
   accent, 24 pt handwriting pitch), white paper, one serif family. */
:root{--paper:#ffffff;--ink:#000000;--grey-1:#4d4d4d;--grey-2:#7a7a7a;--grey-3:#a8a8a8;--pale:#e6e6e6;
  --accent:#2f3e5c;--tint:#d6dbe2;--wash:#f4f6f8;--pitch:1.9rem;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#121418;--ink:#ecebe6;--grey-1:#bdbcb7;--grey-2:#94938e;--grey-3:#6c6b67;--pale:#2c2e33;
  --accent:#a9b2c2;--tint:#3a4558;--wash:#1a1e25;color-scheme:dark}}
:root[data-theme="dark"]{--paper:#121418;--ink:#ecebe6;--grey-1:#bdbcb7;--grey-2:#94938e;--grey-3:#6c6b67;--pale:#2c2e33;
  --accent:#a9b2c2;--tint:#3a4558;--wash:#1a1e25;color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:'Bookify Spectral',Georgia,'Times New Roman',serif;
  font-size:1.0625rem;line-height:1.6;font-kerning:normal}
main{max-width:42rem;margin:0 auto;padding:3.5rem 1rem 4rem}
header{margin-bottom:2rem}
.kicker{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--grey-1);margin:0 0 1rem}
h1{font-weight:500;font-size:2.35rem;line-height:1.15;letter-spacing:-.005em;margin:0}
.subtitle{color:var(--grey-1);font-size:1.12rem;margin:.6rem 0 0}
.instructions{margin:1rem 0 0}
.question{padding:1.6rem 0 1.5rem;border-top:1px solid var(--pale)}
.question:first-of-type{border-top:0;padding-top:.5rem}
.question h2{font-size:.84rem;font-weight:600;color:var(--accent);margin:0 0 .3rem}
.topic{font-weight:400;font-style:italic;color:var(--grey-2)}
.topic::before{content:" — "}
.prompt{margin:0 0 .8rem}
.math{display:inline-block;vertical-align:middle;color:var(--ink)}
.math svg{display:block;height:auto;max-width:100%}
.math.display{display:block;margin:.4rem 0 1rem;text-align:center;overflow-x:auto}
.math.display svg{display:inline-block}
.options{display:grid;gap:.15rem}
.option{position:relative;display:flex;align-items:flex-start;gap:.7rem;padding:.4rem .5rem .4rem 2.15rem;border:1px solid transparent;border-radius:2px;cursor:pointer}
.option:hover{background:var(--wash)}
.option input{position:absolute;left:.55rem;top:.72rem;margin:0;width:.95rem;height:.95rem;appearance:none;-webkit-appearance:none;
  border:1px solid var(--grey-1);border-radius:0;background:var(--paper);cursor:pointer}
.option input[type=radio]{border-radius:50%}
.option input:checked{background:var(--ink);box-shadow:inset 0 0 0 2px var(--paper)}
.option input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.letter{font-weight:600;min-width:1.1ch}
.letter::after{content:"."}
.option.correct{border-color:var(--accent);background:var(--wash)}
.option.correct .letter{color:var(--accent)}
.option.wrong{border:1px dashed var(--grey-3)}
.option.wrong .option-body{text-decoration:line-through;text-decoration-color:var(--grey-2);color:var(--grey-1)}
/* Answer fields are handwriting lines: dotted rules on the workbook pitch. */
.field{display:flex;align-items:flex-end;gap:.5rem}
.field input,.field textarea{font:inherit;color:inherit;background:transparent;border:0;border-radius:0;outline:0;width:100%}
.field input{height:var(--pitch);padding:0 .15rem;border-bottom:1px dotted var(--grey-2)}
.field textarea{display:block;resize:vertical;padding:0 .15rem;line-height:var(--pitch);min-height:calc(var(--pitch) * 5 + 1px);
  background-image:radial-gradient(circle at 1px calc(100% - .5px),var(--grey-3) .6px,transparent .7px);
  background-size:4px var(--pitch);background-position:0 0;background-attachment:local}
.field input:focus{border-bottom:1px solid var(--accent)}
.field textarea:focus{box-shadow:-2px 0 0 var(--accent)}
.field input::placeholder,.field textarea::placeholder{color:var(--grey-3);font-style:italic}
.field.short{max-width:20rem}
.unit{color:var(--grey-1);padding-bottom:.3rem;white-space:nowrap}
.actions{display:flex;align-items:baseline;gap:1rem;margin-top:1rem;flex-wrap:wrap}
button{font:inherit;font-size:.86rem;font-weight:600;color:var(--ink);background:var(--paper);border:1px solid var(--ink);border-radius:2px;padding:.32rem .95rem;cursor:pointer}
button:hover{background:var(--ink);color:var(--paper)}
button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button.primary{background:var(--ink);color:var(--paper)}
button.primary:hover{background:var(--accent);border-color:var(--accent)}
.verdict{font-size:.95rem;font-style:italic;color:var(--grey-1)}
.verdict.good{color:var(--accent);font-style:normal;font-weight:600}
.explain{margin-top:.9rem;padding:.15rem 0 .15rem 1rem;border-left:2px solid var(--accent)}
.explain p{margin:.35rem 0}
.answer{font-weight:600}
footer{margin-top:1.5rem;padding-top:1.25rem;border-top:1px solid var(--ink);display:flex;flex-wrap:wrap;gap:.75rem;align-items:center}
.progress{color:var(--grey-1);font-size:.88rem;margin-right:auto}
.score{width:100%;margin:.75rem 0 0;padding:1rem 1.1rem;background:var(--wash);border-left:2px solid var(--accent);font-size:1.05rem}
.score:focus{outline:0}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.on-submit .check{display:none}
@media (max-width:30rem){main{padding-top:2rem}h1{font-size:1.9rem}}
@media print{:root{--paper:#fff;--ink:#000}footer,.actions{display:none}.question{break-inside:avoid}.explain[hidden]{display:none}}
"""

SCRIPT = r"""
(function(){
  var data = JSON.parse(document.getElementById('quiz-data').textContent);
  var byId = {}; data.questions.forEach(function(q){ byId[q.id] = q; });
  var root = document.querySelector('main');
  var checked = {};

  function norm(s){ return (s || '').normalize('NFKC').trim().toLowerCase().replace(/\s+/g, ' '); }
  function values(section){
    return Array.prototype.filter.call(section.querySelectorAll('input[type=radio],input[type=checkbox]'), function(i){ return i.checked; }).map(function(i){ return i.value; });
  }
  function text(section){ var f = section.querySelector('input[type=text],textarea'); return f ? f.value : ''; }
  function answered(section, q){
    if (q.type === 'single' || q.type === 'multiple' || q.type === 'truefalse') return values(section).length > 0;
    return norm(text(section)) !== '';
  }
  function grade(section, q){
    if (!q.scored) return null;
    if (q.type === 'single' || q.type === 'truefalse') return values(section)[0] === q.answer;
    if (q.type === 'multiple') { var v = values(section).sort(); var a = q.answer.slice().sort(); return v.length === a.length && v.every(function(x, i){ return x === a[i]; }); }
    if (q.type === 'numeric') {
      var raw = norm(text(section)).replace(/\u2212/g, '-').replace(/\s/g, '').replace(',', '.');
      if (!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/.test(raw)) return false;
      var x = parseFloat(raw), v = q.answer.value, tol = q.answer.tolerance || 0;
      return Math.abs(x - v) <= tol + 1e-9 * Math.max(1, Math.abs(v));
    }
    if (q.type === 'short') { var t = norm(text(section)); return q.answer.some(function(a){ return norm(a) === t; }); }
    return null;
  }
  function mark(section, q){
    var ok = grade(section, q);
    var verdict = section.querySelector('.verdict');
    section.querySelector('.explain').hidden = false;
    if (ok === null) { verdict.textContent = 'Self-check: compare with the model answer.'; verdict.className = 'verdict'; }
    else { verdict.textContent = ok ? '\u2713 Correct' : '\u2717 Not quite \u2014 see the answer below.'; verdict.className = 'verdict ' + (ok ? 'good' : 'bad'); }
    if (q.type === 'single' || q.type === 'multiple' || q.type === 'truefalse') {
      var key = [].concat(q.answer);
      section.querySelectorAll('.option').forEach(function(label){
        var input = label.querySelector('input');
        label.classList.toggle('correct', key.indexOf(input.value) >= 0);
        label.classList.toggle('wrong', input.checked && key.indexOf(input.value) < 0);
      });
    }
    checked[q.id] = ok;
    return ok;
  }
  function progress(){
    var done = 0;
    root.querySelectorAll('.question').forEach(function(s){ if (answered(s, byId[s.dataset.question])) done++; });
    document.querySelector('.progress').textContent = 'Answered ' + done + ' of ' + data.questions.length + ' questions';
  }
  function fmt(n){ return Math.round(n * 100) / 100; }

  if (data.feedback === 'on-submit') root.classList.add('on-submit');
  root.querySelectorAll('.question').forEach(function(section){
    var q = byId[section.dataset.question];
    section.querySelector('.check').addEventListener('click', function(){ mark(section, q); });
  });
  root.addEventListener('input', progress);
  root.addEventListener('change', progress);

  document.getElementById('submit').addEventListener('click', function(){
    var got = 0, total = 0;
    root.querySelectorAll('.question').forEach(function(section){
      var q = byId[section.dataset.question];
      var ok = mark(section, q);
      if (q.scored) { total += q.points; if (ok) got += q.points; }
    });
    var pct = total ? got / total : 0;
    var line = 'Your score: ' + fmt(got) + ' of ' + fmt(total) + ' points (' + Math.round(pct * 100) + '%)';
    if (typeof data.passMark === 'number') line += ' \u00b7 ' + (pct >= data.passMark ? 'Pass' : 'Not yet passed');
    var score = document.querySelector('.score');
    score.textContent = line; score.hidden = false; score.focus();
  });
  document.getElementById('reset').addEventListener('click', function(){
    root.querySelectorAll('input[type=radio],input[type=checkbox]').forEach(function(i){ i.checked = false; });
    root.querySelectorAll('input[type=text],textarea').forEach(function(i){ i.value = ''; });
    root.querySelectorAll('.option').forEach(function(l){ l.classList.remove('correct', 'wrong'); });
    root.querySelectorAll('.explain').forEach(function(e){ e.hidden = true; });
    root.querySelectorAll('.verdict').forEach(function(v){ v.textContent = ''; v.className = 'verdict'; });
    document.querySelector('.score').hidden = true;
    checked = {}; progress(); window.scrollTo(0, 0);
  });
  progress();
})();
"""


def render(
    quiz: model.Quiz,
    svgs: dict[tuple[str, bool], str],
    font_css: str,
    answer_text: Callable[[dict[str, Any]], str],
    heading: Callable[[int, dict[str, Any]], str],
) -> str:
    meta = quiz.data["metadata"]
    lang = escape(meta.get("language", "en"))
    title = escape(meta["title"])
    head = []
    if "subtitle" in meta:
        head.append(f'<p class="subtitle">{escape(meta["subtitle"])}</p>')
    count = len(quiz.questions)
    summary = f"{count} question{'s' if count != 1 else ''} · {quiz.total_points():g} points"
    if quiz.auto_points() != quiz.total_points():
        summary += f" ({quiz.auto_points():g} marked automatically)"
    if quiz.settings.get("passMark") is not None:
        summary += f" · Pass mark {round(quiz.settings['passMark'] * 100)}%"
    if "author" in meta:
        summary = f"{escape(meta['author'])} · {summary}"
    head.insert(0, f'<p class="kicker">{summary}</p>')
    head.insert(1, f"<h1>{title}</h1>")
    if "instructions" in meta:
        head.append(f'<p class="instructions">{escape(meta["instructions"])}</p>')
    questions = "".join(
        _question(number, question, svgs, answer_text, heading) for number, question in enumerate(quiz.questions, start=1)
    )
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="generator" content="Bookify">'
        f"<title>{title}</title><style>{font_css}\n{STYLE}</style></head>"
        f'<body><main><header>{"".join(head)}</header>{questions}'
        '<footer><span class="progress" aria-live="polite"></span>'
        '<button type="button" id="reset">Try again</button>'
        '<button type="button" id="submit" class="primary">Submit quiz</button>'
        '<p class="score" tabindex="-1" aria-live="polite" hidden></p></footer></main>'
        f'<script type="application/json" id="quiz-data">{_payload(quiz)}</script>'
        f"<script>{SCRIPT}</script></body></html>\n"
    )
