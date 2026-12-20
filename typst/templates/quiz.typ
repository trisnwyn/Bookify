// Printable quiz: numbered questions with the workbook response spaces, and an
// optional answer key on its own page. Data comes from `bookify quiz build`.
#import "/typst/theme.typ": tokens, fonts, book_base
#import "/typst/blocks.typ": preset-assessment, preset-equation, preset-paragraph, role-label, _render-response-space, _write-lines

#let doc = json(sys.inputs.data)
#let meta = doc.metadata

#set document(title: meta.title, author: meta.at("author", default: ()))
#set page(numbering: "1")
#show: body => book_base(body)

#let inline-math(source) = {
  let value = eval(source, mode: "math")
  math.equation(block: false, if value.func() == math.equation { value.body } else { value })
}

#let option-body(option) = {
  text(weight: 600, option.label + ".")
  h(tokens.workspace.checkbox_gap)
  if "text" in option { option.text }
  if "text" in option and "math" in option { h(tokens.workspace.checkbox_gap) }
  if "math" in option { inline-math(option.math) }
}

#let name-line(label) = block(width: 100%, {
  set text(size: tokens.type.small, fill: tokens.ink.grey_1)
  label
  _write-lines(1, style: "ruled")
})

// Title block
#block(width: 100%, below: tokens.space.after_block, {
  text(size: tokens.type.h1, weight: 500, meta.title)
  if "subtitle" in meta {
    parbreak()
    text(size: tokens.type.h2, style: "italic", meta.subtitle)
  }
})
#if doc.settings.nameField {
  grid(
    columns: (2fr, 1fr),
    column-gutter: tokens.workspace.axis_pad,
    name-line("Name"),
    name-line("Date"),
  )
}

#block(below: tokens.space.between_paragraphs, {
  set text(size: tokens.type.small, fill: tokens.ink.grey_1)
  doc.summary
})
#if "instructions" in meta { preset-paragraph(meta.instructions) }

#for question in doc.questions {
  let body = {
    question.prompt
    if "equation" in question { preset-equation(eval(question.equation, mode: "math")) }
  }
  let space = question.responseSpace
  if space.kind == "choices" {
    space.insert("choices", question.options.map(option-body))
  }
  preset-assessment(title: question.heading, body, response_space: space)
}

#if doc.settings.answerKey == "end" {
  pagebreak()
  text(size: tokens.type.h2, weight: 600, "Answer key")
  for question in doc.questions {
    block(width: 100%, breakable: false, below: tokens.space.between_paragraphs, {
      role-label("assessment", question.heading)
      block(below: tokens.space.after_block, {
        if "answerLabel" in question {
          text(weight: 600, question.answerLabel + ": ")
          question.answerText
        } else {
          text(weight: 600, question.answerText)
        }
        if "answerMath" in question {
          h(tokens.workspace.checkbox_gap)
          inline-math(question.answerMath)
        }
      })
      if "explanation" in question { preset-paragraph(question.explanation) }
      if "explanationEquation" in question {
        preset-equation(eval(question.explanationEquation, mode: "math"))
      }
    })
  }
}
