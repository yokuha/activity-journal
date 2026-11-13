-- Turn the invisible Markdown marker <!-- pagebreak --> into a LaTeX \clearpage.
-- The Markdown itself stays clean for other viewers.
function RawBlock(element)
  if element.format:match('html') and element.text:match('^%s*<!%-%-%s*pagebreak%s*%-%->%s*$') then
    return pandoc.RawBlock('latex', '\\clearpage')
  end
end
