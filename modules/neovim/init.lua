vim.opt.number = true
vim.opt.tabstop = 4
vim.opt.shiftwidth = 4
vim.opt.expandtab = true
vim.opt.showtabline = 2
vim.opt.winborder = "rounded"
vim.opt.termguicolors = true
vim.opt.swapfile = false
vim.opt.cursorline = true

vim.api.nvim_create_autocmd("FileType", {
    pattern = "nix",
    callback = function()
        vim.opt_local.tabstop = 2
        vim.opt_local.shiftwidth = 2
        vim.opt_local.softtabstop = 2
        vim.opt_local.expandtab = true
    end,
})

vim.g.mapleader = " "
if vim.fn.has("wsl") == 1 and vim.fn.executable("wsl-copy") == 1 and vim.fn.executable("wsl-paste") == 1 then
    vim.g.clipboard = {
        name = "Windows Clipboard",
        copy = { ["+"] = { "wsl-copy" }, ["*"] = { "wsl-copy" } },
        paste = { ["+"] = { "wsl-paste" }, ["*"] = { "wsl-paste" } },
        cache_enabled = 0,
    }
end
vim.opt.clipboard = "unnamedplus"

require("oil").setup()
require("gitsigns").setup()

vim.lsp.config("nil_ls", {
    settings = {
        ["nil"] = {
            nix = { flake = { autoArchive = true } },
        },
    },
})

vim.lsp.enable("svelte")
vim.lsp.enable("nil_ls")
vim.lsp.enable("lua_ls")

-- Prefer the packaged parsers and queries over earlier :TSInstall results in site/.
vim.opt.runtimepath:prepend(vim.fn.stdpath("data") .. "/site/pack/hm/start/nvim-treesitter-grammars")

vim.api.nvim_create_autocmd("FileType", {
    callback = function()
        pcall(vim.treesitter.start)
    end,
})

vim.cmd("colorscheme gruvbox")

require("ibl").setup()

require("lualine").setup()

require("marks").setup({
    mappings = {
        set_next = "m,",
        next = "m]",
        preview = "m:",
        set_bookmark0 = "m0",
        prev = false,
    },
})

require("blink.cmp").setup({
    fuzzy = {
        implementation = "rust",
        prebuilt_binaries = { download = false },
    },
    term = { enabled = true },
    sources = {
        default = {
            "lsp",
            "path",
            "buffer",
        },
    },
})

require("telescope").setup({})

local builtin = require("telescope.builtin")

vim.keymap.set("n", "<leader>ff", builtin.find_files, {
    desc = "Find files",
})

vim.keymap.set("n", "<leader>fg", builtin.live_grep, {
    desc = "Live grep",
})
