local filetype_indent = {
    nix = 2,
    yaml = 2,
    lisp = 2,
    haskell = 4,
}

for ft, indent in pairs(filetype_indent) do
    vim.api.nvim_create_autocmd("FileType", {
        pattern = ft,
        callback = function()
            vim.bo.tabstop = indent
            vim.bo.shiftwidth = indent
            vim.bo.expandtab = true
        end,
    })
end

vim.cmd("set expandtab")
vim.cmd("set tabstop=4")
vim.cmd("set softtabstop=4")
vim.cmd("set shiftwidth=4")
vim.g.mapleader = " "
vim.g.background = "light"

vim.opt.swapfile = false
vim.o.cursorline = true

vim.keymap.set('n', '<leader>h', ':nohlsearch<CR>')
vim.wo.number = true

-- vim.opt.clipboard = "unnamedplus"
-- vim.opt.clipboard:append("unnamedplus")

vim.filetype.add({
    extension = {
        xaml = "xml",
    },
})
