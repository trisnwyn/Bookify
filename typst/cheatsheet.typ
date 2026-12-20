// Continuous A4 reference pages. Keep source order and allow natural overflow.
#import "theme.typ": fonts

// A short table taller than this cannot sit whole in one sheet column, so it may break.
#let sheet-column-height = 740pt

#let sheet-base(metadata, body) = {
  set text(font: (fonts.latin, fonts.japanese), size: 8.8pt)
  show math.equation: set text(font: fonts.maths)
  set par(leading: 4.9pt, spacing: 4pt)
  set block(spacing: 4pt)
  set table(inset: (x: 3pt, y: 2pt))
  set columns(gutter: 17pt)
  set page(paper: "a4", columns: 2, margin: (x: 29pt, top: 30pt, bottom: 35pt),
    footer: context {
      set text(size: 8pt, fill: luma(75))
      line(length: 100%, stroke: 0.4pt)
      grid(columns: (1fr, auto), gutter: 10pt, metadata.title, counter(page).display("01"))
    },
  )
  block(width: 100%, sticky: true, below: 8pt, {
    text(size: 17pt, weight: 600, metadata.title)
    if metadata.at("subtitle", default: none) != none {
      parbreak()
      emph(metadata.subtitle)
    }
  })
  body
}

#let sheet-section(section) = {
  let major = section.level == 1
  block(width: 100%, above: 8pt, below: 5pt, sticky: true,
    stroke: (top: if major { 1pt } else { 0.35pt + luma(145) }),
    inset: (top: 4pt), {
      if section.kicker != none {
        text(size: 7.8pt, fill: luma(80), section.kicker)
        parbreak()
      }
      text(size: if major { 12pt } else { 10pt }, weight: 600, section.heading)
    })
  if section.standfirst != none { block(emph(section.standfirst)) }
}

#let sheet-prose(item) = {
  block({
    if item.type == "definition" {
      strong(item.term) + [: ] + item.definition
    } else if item.type == "list" {
      let render = if item.ordered { enum } else { list }
      render(tight: true, indent: 0pt, body-indent: 0.5em, ..item.items)
    } else if item.type == "quote" {
      emph(item.text)
      if "attribution" in item { [ — ] + item.attribution }
    } else {
      if "marker" in item { strong(item.marker) + [ ] }
      if "title" in item { strong(item.title) + [ · ] }
      if item.type == "lead" { emph(item.text) } else { item.text }
    }
  })
  if "note" in item { block(text(size: 8.2pt, style: "italic", item.note)) }
}
