function cpwd --wraps='pwd | wl-copy' --description 'copy the current directory to the Wayland clipboard'
    pwd | wl-copy

end
