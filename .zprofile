# User PATH
typeset -U path
path=(~/.bun/bin ~/opt/altera/24.1std/questa_fe/bin /opt/rocm/bin ~/bin ~/scripts /usr/local/go/bin /home/brandon/.local/bin $path[@])

quartus-17lite() {
    path=(${path:#*altera/*/quartus/bin})
    path=(~/opt/altera/17.0lite/quartus/bin $path[@])
    export QSYS_ROOTDIR="/home/brandon/opt/altera/24.1std/quartus/sopc_builder/bin"
}

quartus-17() {
    path=(${path:#*altera/*/quartus/bin})
    path=(~/opt/altera/17.0std/quartus/bin $path[@])
    export QSYS_ROOTDIR="/home/brandon/opt/altera/24.1std/quartus/sopc_builder/bin"
}

quartus-24() {
    path=(${path:#*altera/*/quartus/bin})
    path=(~/opt/altera/24.1std/quartus/bin $path[@])
    export QSYS_ROOTDIR="/home/brandon/opt/altera/24.1std/quartus/sopc_builder/bin"
}

quartus-17

# Lattice Diamond ships 32-bit .so files (libz.so etc.) in bin/lin64, which
# poison cmake/find_library for any unrelated build. Load it on demand only.
diamond() {
    path=(/home/brandon/opt/lscc/diamond/3.14/bin/lin64 $path[@])
}

# `up`: run a full upgrade, then auto-rebuild eternalterminal if a protobuf/abseil
# soname bump orphaned it (the AUR never auto-rebuilds; see rebuild-detector).
# Shows any OTHER packages needing a rebuild too, but only et is rebuilt automatically.
up() {
    yay -Syu "$@"
    local broken; broken=$(checkrebuild 2>/dev/null)
    [[ -n $broken ]] && { echo ">> packages linking missing/updated libs:"; echo "$broken"; }
    if grep -qw eternalterminal <<<"$broken"; then
        local pkg; pkg=$(pacman -Qmq 2>/dev/null | grep -E '^eternalterminal(-client|-server)?$' | head -1)
        echo ">> auto-rebuilding ${pkg:-eternalterminal} against current protobuf/abseil"
        yay -S "${pkg:-eternalterminal}" --rebuild --noconfirm
        systemctl is-enabled et.service &>/dev/null && \
            sudo systemctl reset-failed et.service && sudo systemctl restart et.service
    fi
}

# Hex to decimal, decimal to hex. Ex:
# $ h2d FF
# 255
h2d(){
  echo "ibase=16; $@"|bc
}
d2h(){
  echo "obase=16; $@"|bc
}

backup() {
    systemctl start system-backup.service
}

backuplog() {
    journalctl -u system-backup --since=today
}

alias cclip='xclip -selection clipboard'
alias ll='ls -lah'
alias unixtime="date +%s"

lpasspass() {
    if [[ $# -eq 0 ]] ; then
        echo "usage: lpasspass <account-name>"
    else
        lpass show --password $1
    fi
}

# Pull latest MAME source
mamepull() {
    cd ~/src/mame && git pull
}

saydone() {
  espeak --stdout "task finished" -v en-us | paplay
}

slack() {
  flatpak run com.slack.Slack
}

alias top="sudo htop"
# alias cat="bat"
alias du="ncdu --color dark -rr -x --exclude .git --exclude node_modules --enable-delete"

# start x on login -- see .xinitrc for default window manager
# if [ -z "$DISPLAY" ] && [ -n "$XDG_VTNR" ] && [ "$XDG_VTNR" -eq 1 ]; then
#   exec startx
# fi

# start sway on login
# if [ $(tty) = "/dev/tty1" ]; then
#     XKB_DEFAULT_LAYOUT=us exec sway
#     exit 0
# fi

export PATH=$PATH:$(npm get prefix)/bin

# At login, rebuild tmux sessions with their Claude panes after a reboot or power
# loss (~/scripts/tmux-claude-state). Skipped inside tmux, whose panes are login
# shells too, and inside systemd (INVOCATION_ID), where tmux-claude-restore.service
# runs it itself. Sessions that already exist are left alone.
[[ -z $TMUX && -z $INVOCATION_ID ]] && ~/scripts/tmux-claude-state restore &>/dev/null &!


# Added by Antigravity CLI installer
export PATH="/home/brandon/.local/bin:$PATH"
