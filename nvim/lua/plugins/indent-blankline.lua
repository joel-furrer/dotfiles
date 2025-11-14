return {
    "lukas-reineke/indent-blankline.nvim",
    main = "ibl",
    opts = {
        indent = {
            char = "│",
            highlight = { 
                "Indent1", "Indent2", "Indent3", "Indent4", "Indent5", "Indent6", 
                "Indent7", "Indent8", "Indent9", "Indent10", "Indent11", "Indent12", 
                "Indent13", "Indent14", "Indent15", "Indent16", "Indent17", "Indent18", 
                "Indent19", "Indent20"
            },
        },
    },
    config = function(_, opts)
        local highlights = {
            Indent1 = "#3a3a3a",
            Indent2 = "#4a4a4a",
            Indent3 = "#5a5a5a",
            Indent4 = "#6a6a6a",
            Indent5 = "#7a7a7a",
            Indent6 = "#8a8a8a",
            Indent7 = "#999999",
            Indent8 = "#aaaaaa",
            Indent9 = "#b9b9b9",
            Indent10 = "#c8c8c8",
            Indent11 = "#d7d7d7",
            Indent12 = "#e6e6e6",
            Indent13 = "#f5f5f5",
            Indent14 = "#ffffff",
            Indent15 = "#e1e1e1",
            Indent16 = "#d0d0d0",
            Indent17 = "#bfbfbf",
            Indent18 = "#afafaf",
            Indent19 = "#9f9f9f",
            Indent20 = "#8f8f8f",
        }

        for group, color in pairs(highlights) do
            vim.api.nvim_set_hl(0, group, { fg = color, nocombine = true })
        end

        require("ibl").setup(opts)
    end,
}

