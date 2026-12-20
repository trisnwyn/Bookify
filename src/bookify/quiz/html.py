"""Render a quiz as one self-contained, offline, interactive HTML page.

The page follows familiar quiz conventions: one card per question, native
radio buttons, checkboxes and text fields, a sticky progress bar, "Check
answer" that is enabled once a question is answered and then locks it, labelled
Correct / Incorrect feedback, and a results summary with a per-question review.
Bookify's type (Spectral, STIX Two Math via SVG) and navy accent carry the brand.

Nothing is fetched or stored. The answers ship inside the page, so it suits
self-study and practice, not a proctored exam.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any, Callable

from bookify.quiz import model

LETTERS = "ABCDEFGH"
# Every string the interface itself can show, so the font subset covers it.
UI_TEXT = (
    "Check answer Submit quiz Try again Review answers Show model answer Correct Incorrect Correct answer "
    "Model answer Compare your answer with the model answer. Your score points Passed Not passed yet "
    "Question of answered Select one answer. Select all that apply. Enter a number. Type your answer. "
    "Write your answer. Self-marked point points questions Pass mark Results Not answered True False "
    "Practice quiz unit marked automatically "
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,:;!?()[]%+−-–—·±×÷=<>/'\"’“”…✓✗"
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
    return f'<div class="options" role="{"group" if kind == "multiple" else "radiogroup"}" aria-labelledby="p-{qid}">{"".join(rows)}</div>'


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
            f'<div class="field"><input type="text" autocomplete="off" name="{qid}" '
            f'aria-labelledby="p-{qid}" placeholder="Your answer"></div>'
        )
    return (
        f'<div class="field"><textarea name="{qid}" rows="5" aria-labelledby="p-{qid}" '
        f'placeholder="Write your answer"></textarea></div>'
    )


def _question(number: int, total: int, question: dict[str, Any], svgs, answer_text) -> str:
    qid = question["id"]
    pts = model.points(question)
    points = f"{pts:g} point{'' if pts == 1 else 's'}"
    if not model.scored(question):
        points += " · Self-marked"
    topic = f'<span class="tag">{escape(question["topic"])}</span>' if "topic" in question else ""
    body = [f'<p class="prompt" id="p-{qid}">{escape(question["prompt"])}</p>']
    if "equation" in question:
        body.append(_math(svgs, question["equation"], True))
    body.append(f'<p class="hint">{HINTS[question["type"]]}</p>')

    if question["type"] == "open":
        answer_line = f'<p class="key"><strong>Model answer.</strong> {escape(answer_text(question))}</p>'
    else:
        answer_line = f'<p class="key"><strong>Correct answer:</strong> {escape(answer_text(question))}</p>'
    explain = [answer_line]
    if "explanation" in question:
        explain.append(f'<p>{escape(question["explanation"])}</p>')
    if "explanationEquation" in question:
        explain.append(_math(svgs, question["explanationEquation"], True))
    button = "Show model answer" if question["type"] == "open" else "Check answer"
    return (
        f'<section class="card question" id="q-{qid}" data-question="{qid}" aria-labelledby="h-{qid}">'
        f'<div class="q-head"><h2 id="h-{qid}">Question {number} <span class="of">of {total}</span></h2>'
        f'<span class="pill">{points}</span></div>{topic}'
        f'{"".join(body)}{_response(question, svgs)}'
        f'<div class="feedback" role="status" hidden>'
        f'<p class="feedback-title"><span class="fb-icon"></span><span class="fb-text"></span></p>'
        f'{"".join(explain)}</div>'
        f'<div class="actions"><button type="button" class="btn btn-primary check" disabled>{button}</button></div>'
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
.topbar{position:sticky;top:0;z-index:5;background:var(--surface);border-bottom:1px solid var(--border)}
.topbar-inner{max-width:44rem;margin:0 auto;padding:.7rem 1rem;display:flex;align-items:center;gap:1rem}
.topbar-title{font-weight:600;font-size:.95rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;flex:1}
.progress-label{font-size:.85rem;color:var(--muted);white-space:nowrap}
.bar{height:3px;background:var(--border)}
.bar span{display:block;height:100%;width:0;background:var(--primary);transition:width .2s ease}
main{max-width:44rem;margin:0 auto;padding:1.5rem 1rem 3rem;display:grid;gap:1rem}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:1.5rem;box-shadow:var(--shadow)}
.intro .eyebrow{margin:0 0 .35rem;font-size:.8rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--primary)}
.intro h1{margin:0;font-size:2rem;font-weight:500;line-height:1.2}
.intro .subtitle{margin:.35rem 0 0;color:var(--muted);font-size:1.1rem}
.intro .instructions{margin:1rem 0 0}
.facts{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0 0;padding:0;list-style:none}
.facts li{font-size:.85rem;color:var(--muted);border:1px solid var(--border);border-radius:999px;padding:.15rem .7rem}
.q-head{display:flex;justify-content:space-between;align-items:baseline;gap:1rem;margin-bottom:.6rem}
.q-head h2{margin:0;font-size:.85rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--primary)}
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
.locked .option.is-correct{border-color:var(--success);background:var(--success-soft)}
.locked .option.is-correct .mark-ok{display:block;color:var(--success)}
.locked .option.is-wrong{border-color:var(--danger);background:var(--danger-soft)}
.locked .option.is-wrong .mark-bad{display:block;color:var(--danger)}
.locked .option{cursor:default}
.locked .option:hover{border-color:var(--border)}
.locked .option:not(.is-correct):not(.is-wrong){opacity:.75}
.field{display:flex;align-items:center;gap:.6rem}
.field input,.field textarea{font:inherit;color:var(--text);background:var(--surface);border:1px solid var(--border-strong);border-radius:var(--radius-sm);padding:.6rem .8rem;width:100%}
.field input{height:3rem}
.field.short input{max-width:12rem}
.field textarea{min-height:8rem;resize:vertical;line-height:1.5}
.field input:focus,.field textarea:focus{outline:2px solid var(--primary);outline-offset:1px;border-color:var(--primary)}
.field input::placeholder,.field textarea::placeholder{color:var(--subtle)}
.field.is-correct input{border-color:var(--success);background:var(--success-soft)}
.field.is-wrong input{border-color:var(--danger);background:var(--danger-soft)}
.unit{color:var(--muted)}
.actions{display:flex;gap:.75rem;margin-top:1.1rem;flex-wrap:wrap}
.btn{font:inherit;font-size:.95rem;font-weight:600;min-height:2.6rem;padding:.45rem 1.15rem;border-radius:var(--radius-sm);border:1px solid var(--border-strong);background:var(--surface);color:var(--text);cursor:pointer}
.btn:hover{background:var(--bg)}
.btn:focus-visible{outline:2px solid var(--primary);outline-offset:2px}
.btn-primary{background:var(--primary);border-color:var(--primary);color:var(--on-primary)}
.btn-primary:hover{background:var(--primary-hover);border-color:var(--primary-hover)}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn:disabled:hover{background:var(--primary)}
.locked .check{display:none}
.feedback{margin-top:1rem;padding:.9rem 1rem;border-radius:var(--radius-sm);border:1px solid var(--border);border-left-width:4px;background:var(--info-soft)}
.feedback p{margin:.3rem 0}
.feedback-title{display:flex;align-items:center;gap:.5rem;font-weight:600;margin-top:0!important}
.feedback.good{border-color:var(--success);background:var(--success-soft)}
.feedback.good .feedback-title{color:var(--success)}
.feedback.bad{border-color:var(--danger);background:var(--danger-soft)}
.feedback.bad .feedback-title{color:var(--danger)}
.feedback.info{border-color:var(--primary)}
.feedback.info .feedback-title{color:var(--primary)}
.feedback.good .key{display:none}
.submit-card{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap}
.submit-card p{margin:0;color:var(--muted)}
.results h2{margin:0 0 .25rem;font-size:.85rem;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--primary)}
.score{margin:0;font-size:1.25rem;font-weight:600}
.score:focus{outline:0}
.badge{display:inline-block;margin-top:.6rem;font-size:.85rem;font-weight:600;border-radius:999px;padding:.15rem .75rem;border:1px solid currentColor}
.badge.pass{color:var(--success);background:var(--success-soft)}
.badge.fail{color:var(--danger);background:var(--danger-soft)}
.review{list-style:none;margin:1.1rem 0 0;padding:0;border-top:1px solid var(--border)}
.review li{border-bottom:1px solid var(--border)}
.review a{display:flex;align-items:center;gap:.6rem;padding:.6rem 0;color:var(--text);text-decoration:none}
.review a:hover .r-name{text-decoration:underline}
.review .r-name{flex:1}
.review .r-pts{color:var(--muted);font-size:.9rem}
.review .ok{color:var(--success)}.review .bad{color:var(--danger)}.review .na{color:var(--subtle)}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.on-submit .check{display:none}
@media (max-width:30rem){.card{padding:1.15rem}.intro h1{font-size:1.65rem}.prompt{font-size:1.08rem}}
@media print{body{background:#fff}.topbar,.actions,.submit-card,.results{display:none}.card{box-shadow:none;break-inside:avoid}}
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

  var data = JSON.parse(document.getElementById('quiz-data').textContent);
  var byId = {}; data.questions.forEach(function(q){ byId[q.id] = q; });
  var main = document.querySelector('main');
  var sections = Array.prototype.slice.call(document.querySelectorAll('.question'));
  var OK = document.getElementById('icon-ok').innerHTML;
  var BAD = document.getElementById('icon-bad').innerHTML;
  var INFO = document.getElementById('icon-info').innerHTML;

  function controls(section){ return Array.prototype.slice.call(section.querySelectorAll('input,textarea')); }
  function response(section){
    var values = [], text = '';
    controls(section).forEach(function(c){
      if (c.type === 'radio' || c.type === 'checkbox') { if (c.checked) values.push(c.value); }
      else text = c.value;
    });
    return {values: values, text: text};
  }
  function answered(section){ var r = response(section); return r.values.length > 0 || norm(r.text) !== ''; }

  function reveal(section){
    var q = byId[section.dataset.question];
    var ok = grade(q, response(section));
    var box = section.querySelector('.feedback');
    var title = box.querySelector('.fb-text');
    var icon = box.querySelector('.fb-icon');
    box.classList.remove('good', 'bad', 'info');
    if (ok === null) { box.classList.add('info'); title.textContent = 'Compare your answer with the model answer.'; icon.innerHTML = INFO; }
    else if (ok) { box.classList.add('good'); title.textContent = 'Correct'; icon.innerHTML = OK; }
    else { box.classList.add('bad'); title.textContent = answered(section) ? 'Incorrect' : 'Not answered'; icon.innerHTML = BAD; }
    box.hidden = false;
    if (q.type === 'single' || q.type === 'multiple' || q.type === 'truefalse') {
      var key = [].concat(q.answer);
      section.querySelectorAll('.option').forEach(function(label){
        var input = label.querySelector('input');
        var right = key.indexOf(input.value) >= 0;
        label.classList.toggle('is-correct', right);
        label.classList.toggle('is-wrong', input.checked && !right);
      });
    } else if (q.type !== 'open') {
      var field = section.querySelector('.field');
      field.classList.toggle('is-correct', ok === true);
      field.classList.toggle('is-wrong', ok === false);
    }
    section.classList.add('locked');
    controls(section).forEach(function(c){ c.disabled = true; });
    return ok;
  }

  function progress(){
    var done = sections.filter(answered).length;
    document.querySelector('.progress-label').textContent = done + ' of ' + sections.length + ' answered';
    document.querySelector('.bar span').style.width = (100 * done / sections.length) + '%';
    document.querySelector('.submit-card p').textContent = done + ' of ' + sections.length + ' questions answered';
    sections.forEach(function(s){ s.querySelector('.check').disabled = !answered(s); });
  }

  if (data.feedback === 'on-submit') main.classList.add('on-submit');
  sections.forEach(function(section){
    section.querySelector('.check').addEventListener('click', function(){ reveal(section); });
  });
  main.addEventListener('input', progress);
  main.addEventListener('change', progress);

  document.getElementById('submit').addEventListener('click', function(){
    var responses = {};
    sections.forEach(function(s){ responses[s.dataset.question] = response(s); reveal(s); });
    var result = score(data, responses);
    var card = document.querySelector('.results');
    card.querySelector('.score').textContent = result.line;
    var badge = card.querySelector('.badge');
    if (result.passed === null) { badge.hidden = true; }
    else { badge.hidden = false; badge.className = 'badge ' + (result.passed ? 'pass' : 'fail'); badge.textContent = result.passed ? 'Passed' : 'Not passed yet'; }
    card.querySelectorAll('.review li').forEach(function(li){
      var q = byId[li.dataset.question];
      var ok = result.results[q.id];
      var mark = li.querySelector('.r-mark');
      mark.className = 'r-mark ' + (ok === null ? 'na' : ok ? 'ok' : 'bad');
      mark.innerHTML = ok === null ? INFO : ok ? OK : BAD;
      li.querySelector('.r-pts').textContent = ok === null ? 'Self-marked' : fmt(ok ? q.points : 0) + ' / ' + fmt(q.points);
    });
    card.hidden = false;
    document.querySelector('.submit-card').hidden = true;
    card.scrollIntoView({block: 'start'});
    card.querySelector('.score').focus({preventScroll: true});
  });

  document.getElementById('reset').addEventListener('click', function(){
    sections.forEach(function(s){
      controls(s).forEach(function(c){ c.disabled = false; if (c.type === 'radio' || c.type === 'checkbox') c.checked = false; else c.value = ''; });
      s.classList.remove('locked');
      s.querySelectorAll('.option').forEach(function(l){ l.classList.remove('is-correct', 'is-wrong'); });
      var f = s.querySelector('.field'); if (f) f.classList.remove('is-correct', 'is-wrong');
      s.querySelector('.feedback').hidden = true;
    });
    document.querySelector('.results').hidden = true;
    document.querySelector('.submit-card').hidden = false;
    progress();
    window.scrollTo(0, 0);
  });
  progress();
})(typeof globalThis !== 'undefined' ? globalThis : this);
"""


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
    intro = [f'<p class="eyebrow">{escape(meta.get("author", "Quiz"))}</p>', f"<h1>{title}</h1>"]
    if "subtitle" in meta:
        intro.append(f'<p class="subtitle">{escape(meta["subtitle"])}</p>')
    if "instructions" in meta:
        intro.append(f'<p class="instructions">{escape(meta["instructions"])}</p>')
    intro.append('<ul class="facts">' + "".join(f"<li>{escape(fact)}</li>" for fact in facts) + "</ul>")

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
        f"<title>{title}</title><style>{font_css}\n{STYLE}</style></head><body>"
        f'<div class="topbar"><div class="topbar-inner"><span class="topbar-title">{title}</span>'
        '<span class="progress-label" aria-live="polite"></span></div>'
        '<div class="bar" aria-hidden="true"><span></span></div></div>'
        f'<main><section class="card intro">{"".join(intro)}</section>{questions}'
        '<section class="card submit-card"><p></p>'
        '<button type="button" id="submit" class="btn btn-primary">Submit quiz</button></section>'
        '<section class="card results" aria-labelledby="results-h" hidden><h2 id="results-h">Results</h2>'
        '<p class="score" tabindex="-1"></p><span class="badge" hidden></span>'
        f'<ul class="review">{review}</ul>'
        '<div class="actions"><button type="button" id="reset" class="btn">Try again</button></div></section>'
        "</main>"
        f'<template id="icon-ok">{ICON_OK}</template><template id="icon-bad">{ICON_BAD}</template>'
        f'<template id="icon-info">{ICON_INFO}</template>'
        f'<script type="application/json" id="quiz-data">{_payload(quiz)}</script>'
        f"<script>{SCRIPT}</script></body></html>\n"
    )
