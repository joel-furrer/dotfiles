function cpwd --description 'Copy the current directory to the clipboard'
    if command -q wsl-copy
        printf '%s' "$PWD" | command wsl-copy
    else
        printf '%s' "$PWD" | command wl-copy
    end
end
