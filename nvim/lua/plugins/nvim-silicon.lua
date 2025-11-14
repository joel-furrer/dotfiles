return {
	"michaelrommel/nvim-silicon",
	lazy = true,
	cmd = "Silicon",
    config = function()
        require("nvim-silicon").setup({
            font = "JetBrainsMono Nerd Font=34",
            theme = "gruvbox-dark"
        })
    end
}
