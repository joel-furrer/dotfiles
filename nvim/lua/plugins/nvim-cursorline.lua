return {
    "yamatsum/nvim-cursorline",
    config = function()
        require('nvim-cursorline').setup {
            cursorline = {
                enable = true,
                timeout = 50,
                number = false,
            },
            cursorword = {
                enable = true,
                min_length = 3,
                hl = { underline = true, bold = true },
            }
        }
    end
}

