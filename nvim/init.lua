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
if vim.fn.has("wsl") == 1 and vim.fn.executable("wsl-copy") == 1 then
    vim.g.clipboard = {
        name = "Windows Clipboard",
        copy = { ["+"] = { "wsl-copy" }, ["*"] = { "wsl-copy" } },
        paste = { ["+"] = { "wsl-paste" }, ["*"] = { "wsl-paste" } },
        cache_enabled = 0,
    }
end
vim.opt.clipboard = "unnamedplus"

vim.pack.add({
    { src = "https://github.com/ellisonleao/gruvbox.nvim" },
    { src = "https://github.com/nvim-treesitter/nvim-treesitter", version = "main" },
    { src = "https://github.com/lewis6991/gitsigns.nvim" },
    { src = "https://github.com/lukas-reineke/indent-blankline.nvim" },
    { src = "https://github.com/nvim-lualine/lualine.nvim" },
    { src = "https://github.com/chentoast/marks.nvim" },
    { src = "https://github.com/Saghen/blink.lib" },
    { src = "https://github.com/Saghen/blink.cmp" },
    { src = "https://github.com/nvim-lua/plenary.nvim" },
    { src = "https://github.com/nvim-telescope/telescope.nvim" },
    { src = "https://github.com/mrcjkb/rustaceanvim", version = vim.version.range("^9") },
    { src = "https://github.com/neovim/nvim-lspconfig" },
    { src = "https://github.com/stevearc/oil.nvim" },
})

require("oil").setup()
require("gitsigns").setup()

vim.lsp.enable("svelte")
vim.lsp.enable("nil_ls")
vim.lsp.enable("lua_ls")

require("nvim-treesitter").install({
    "svelte",
    "html",
    "javascript",
    "typescript",
    "css",
})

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

local blink = require("blink.cmp")
if not blink.library_available() then
    blink.build():wait()
end
blink.setup({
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
