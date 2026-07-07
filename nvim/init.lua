vim.opt.number = true
vim.opt.tabstop = 4
vim.opt.shiftwidth = 4
vim.opt.showtabline = 4
vim.opt.winborder = "rounded"
vim.opt.termguicolors = true
vim.opt.swapfile = false
vim.opt.cursorline = true

vim.api.nvim_create_autocmd("FileType", {
  pattern = "nix",
  callback = function()
    vim.opt_local.tabstop = 2
    vim.opt_local.shiftwidth = 2
  end,
})

vim.pack.add({
        { src = "https://github.com/ellisonleao/gruvbox.nvim" },
        { src = "https://github.com/nvim-treesitter/nvim-treesitter", version = "main" },
        { src = "https://github.com/lewis6991/gitsigns.nvim" },
        { src = "https://github.com/lukas-reineke/indent-blankline.nvim" },
        { src = "https://github.com/nvim-lualine/lualine.nvim" },
        { src = "https://github.com/chentoast/marks.nvim" },
})

vim.cmd("colorscheme gruvbox")

require("ibl").setup()

require('lualine').setup()

require'marks'.setup {
  mappings = {
    set_next = "m,",
    next = "m]",
    preview = "m:",
    set_bookmark0 = "m0",
    prev = false
  }
}
