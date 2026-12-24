// One page per formula, sized to its ink, for the interactive quiz. The HTML
// inlines each page as SVG so formulas match the printed quiz exactly.
#import "/typst/theme.typ": tokens, fonts

#let doc = json(sys.inputs.data)

#set page(width: auto, height: auto, margin: tokens.cover.inset, fill: none)
// Size each page to the glyphs' real bounds. The default line box (cap height
// to baseline) clips anything taller, such as an inline fraction's denominator.
#set text(font: (fonts.latin, fonts.japanese), size: tokens.type.body, top-edge: "bounds", bottom-edge: "bounds")
#show math.equation: set text(font: fonts.maths)

#for (index, item) in doc.math.enumerate() {
  if index > 0 { pagebreak() }
  let value = eval(item.source, mode: "math")
  let body = if value.func() == math.equation { value.body } else { value }
  math.equation(block: item.display, body)
}
