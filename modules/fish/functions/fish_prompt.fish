function fish_prompt
    set_color -o red
    printf '['
    set_color yellow
    printf %s "$USER"
    set_color green
    printf '@'
    set_color blue
    printf %s (prompt_hostname)
    set_color red
    printf '] '

    set_color magenta
    fish_git_prompt '( %s ) '

    set_color cyan
    printf %s (prompt_pwd)
    set_color normal
    printf ' $ '
end
