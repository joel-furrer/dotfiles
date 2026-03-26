vim.cmd [[
    highlight Indent1 guifg=#FF5733 gui=nocombine
    highlight Indent2 guifg=#33FF57 gui=nocombine
    highlight Indent3 guifg=#3357FF gui=nocombine
    highlight Indent4 guifg=#FF33A1 gui=nocombine
    highlight Indent5 guifg=#FFD700 gui=nocombine
    highlight Indent6 guifg=#00FFFF gui=nocombine
]]

local function set_markdown_headings()
    vim.api.nvim_set_hl(0, "@markup.heading.1.markdown", { fg = "#fb4934", bold = true }) -- red
    vim.api.nvim_set_hl(0, "@markup.heading.2.markdown", { fg = "#fe8019", bold = true }) -- orange
    vim.api.nvim_set_hl(0, "@markup.heading.3.markdown", { fg = "#fabd2f", bold = true }) -- yellow
    vim.api.nvim_set_hl(0, "@markup.heading.4.markdown", { fg = "#b8bb26", bold = true }) -- green
    vim.api.nvim_set_hl(0, "@markup.heading.5.markdown", { fg = "#83a598", bold = true }) -- blue
    vim.api.nvim_set_hl(0, "@markup.heading.6.markdown", { fg = "#d3869b", bold = true }) -- purple

    vim.api.nvim_set_hl(0, "@markup.heading.1.delimiter.markdown", { fg = "#cc241d" })
    vim.api.nvim_set_hl(0, "@markup.heading.2.delimiter.markdown", { fg = "#d65d0e" })
    vim.api.nvim_set_hl(0, "@markup.heading.3.delimiter.markdown", { fg = "#d79921" })
    vim.api.nvim_set_hl(0, "@markup.heading.4.delimiter.markdown", { fg = "#98971a" })
    vim.api.nvim_set_hl(0, "@markup.heading.5.delimiter.markdown", { fg = "#458588" })
    vim.api.nvim_set_hl(0, "@markup.heading.6.delimiter.markdown", { fg = "#b16286" })
end

vim.api.nvim_create_autocmd("ColorScheme", {
    callback = set_markdown_headings,
})

set_markdown_headings()

