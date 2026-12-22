-- Head of a strength session: put the muscle figure to the right of title, date,
-- link and numbers. The Markdown marks the head with <!-- strength-head --> ...
-- <!-- /strength-head --> and holds the figure as an SVG image; the PDF uses the
-- PDF version of that figure, written next to it.
-- <!-- strength-sets --> precedes the set table, which gets fixed column widths
-- (GFM pipe tables do not wrap otherwise) and a smaller font.
local LEFT = '0.64\\textwidth'
local RIGHT = '0.33\\textwidth'
local SET_WIDTHS = {0.40, 0.30, 0.12, 0.11, 0.07}

local function is_marker(block, name)
  return block.t == 'RawBlock' and block.format:match('html')
    and block.text:match('^%s*<!%-%-%s*' .. name .. '%s*%-%->%s*$')
end

local function figure_image(block)
  if (block.t == 'Para' or block.t == 'Plain') and #block.content == 1
    and block.content[1].t == 'Image' then
    return block.content[1]
  end
end

local function wrap(head)
  local image
  local text = {}
  for _, block in ipairs(head) do
    local found = figure_image(block)
    if found and found.src:match('%.svg$') then
      image = found
    else
      table.insert(text, block)
    end
  end
  if not image then
    return text
  end
  local pdf = pandoc.Image({}, image.src:gsub('%.svg$', '.pdf'), '', {width = '100%'})
  local result = {pandoc.RawBlock('latex',
    '\\noindent\\begin{minipage}[t]{' .. LEFT .. '}\\vspace{0pt}')}
  for _, block in ipairs(text) do
    table.insert(result, block)
  end
  table.insert(result, pandoc.RawBlock('latex',
    '\\end{minipage}\\hfill\\begin{minipage}[t]{' .. RIGHT .. '}\\vspace{0pt}'))
  table.insert(result, pandoc.Plain({pdf}))
  table.insert(result, pandoc.RawBlock('latex', '\\end{minipage}\\par\\medskip'))
  return result
end

local function set_table(tbl)
  if #tbl.colspecs == #SET_WIDTHS then
    for i, spec in ipairs(tbl.colspecs) do
      tbl.colspecs[i] = {spec[1], SET_WIDTHS[i]}
    end
  end
  return {pandoc.RawBlock('latex', '\\begingroup\\small'), tbl,
          pandoc.RawBlock('latex', '\\endgroup')}
end

function Pandoc(doc)
  local blocks = {}
  local head
  local sets = false
  for _, block in ipairs(doc.blocks) do
    if is_marker(block, 'strength%-sets') then
      sets = true
    elseif sets and block.t == 'Table' then
      for _, item in ipairs(set_table(block)) do
        table.insert(blocks, item)
      end
      sets = false
    elseif is_marker(block, 'strength%-head') then
      head = {}
    elseif is_marker(block, '/strength%-head') and head then
      for _, item in ipairs(wrap(head)) do
        table.insert(blocks, item)
      end
      head = nil
    elseif head then
      table.insert(head, block)
    else
      table.insert(blocks, block)
    end
  end
  doc.blocks = blocks
  return doc
end
