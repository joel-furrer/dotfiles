assert(vim.v.errmsg == "", vim.v.errmsg)
assert(vim.g.colors_name == "gruvbox")
for _, m in ipairs({
    "gruvbox",
    "nvim-treesitter",
    "gitsigns",
    "ibl",
    "lualine",
    "marks",
    "blink.lib",
    "blink.cmp",
    "plenary",
    "telescope",
    "rustaceanvim",
    "lspconfig",
    "oil",
}) do
    assert(require(m), m)
end
local fuzzy = require("blink.cmp.fuzzy")
assert(
    vim.wait(3000, function()
        return fuzzy.implementation == package.loaded.blink_cmp_fuzzy
    end),
    "Blink did not load its native matcher"
)
local start, stop = fuzzy.get_keyword_range("a word", 6, "prefix")
assert(start == 2 and stop == 6, "Unexpected Blink keyword range")
assert(not require("blink.cmp.config").fuzzy.prebuilt_binaries.download)
assert(vim.lsp.config.nil_ls.settings["nil"].nix.flake.autoArchive)
for _, server in ipairs({ "nil_ls", "svelte", "lua_ls" }) do
    assert(vim.lsp.is_enabled(server), server)
end
for _, tool in ipairs({ "nil", "svelteserver", "lua-language-server", "rust-analyzer" }) do
    local path = vim.fn.exepath(tool)
    assert(path:match("^/nix/store/"), tool)
end
assert(vim.system({ "rust-analyzer", "--version" }):wait().code == 0)
for _, key in ipairs({ " ff", " fg", "m,", "m]", "m:", "m0" }) do
    assert(vim.fn.maparg(key, "n", false, true).lhs, key)
end
for _, lang in ipairs({ "svelte", "html", "javascript", "typescript", "css" }) do
    local parser = vim.treesitter.get_string_parser("", lang)
    assert(parser:parse()[1], lang)
    assert(vim.treesitter.query.get(lang, "highlights"), lang)
end
vim.bo.filetype = "html"
assert(vim.treesitter.highlighter.active[vim.api.nvim_get_current_buf()], "HTML highlighting did not start")
assert(vim.v.errmsg == "", vim.v.errmsg)
vim.cmd("qa!")
