# ~/.bashrc: executed by bash(1) for non-login shells.
# see /usr/share/doc/bash/examples/startup-files (in the package bash-doc)
# for examples

# If not running interactively, don't do anything
case $- in
    *i*) ;;
      *) return;;
esac

# don't put duplicate lines or lines starting with space in the history.
# See bash(1) for more options
HISTCONTROL=ignoreboth

# append to the history file, don't overwrite it
shopt -s histappend

# for setting history length see HISTSIZE and HISTFILESIZE in bash(1)
HISTSIZE=1000
HISTFILESIZE=2000

# check the window size after each command and, if necessary,
# update the values of LINES and COLUMNS.
shopt -s checkwinsize

# If set, the pattern "**" used in a pathname expansion context will
# match all files and zero or more directories and subdirectories.
#shopt -s globstar

# make less more friendly for non-text input files, see lesspipe(1)
#[ -x /usr/bin/lesspipe ] && eval "$(SHELL=/bin/sh lesspipe)"

# set variable identifying the chroot you work in (used in the prompt below)
if [ -z "${debian_chroot:-}" ] && [ -r /etc/debian_chroot ]; then
    debian_chroot=$(cat /etc/debian_chroot)
fi

# >>> prompt >>>
# Colours of the prompt; the Appearance page of quick-settings writes other ones to the file.
__ui_accent='107;170;238' __ui_accent2='80;143;236' __ui_dim='87;99;107' __ui_soft='151;165;175' __ui_text='226;228;232'
if [ -r ~/.config/appearance/prompt.sh ]; then
    . ~/.config/appearance/prompt.sh
fi
# A terminal that shows all colours gets the prompt in colour, any other one a plain one.
case "$TERM" in
    xterm-color|*-256color) __ps_color=1 ;;
    *) __ps_color= ;;
esac

# Turkish flag in the prompt. urxvt cannot join the two regional-indicator
# letters of the flag emoji into one glyph, so it gets a small flag of its own:
# white crescent and star on flag red, two cells wide like the emoji.
case "$TERM" in
    rxvt*) __ps_flag='☾★' __ps_flag_look='\[\e[0;48;2;227;10;23;1;38;2;255;255;255m\]' ;;
    *)     __ps_flag='🇹🇷' __ps_flag_look= ;;
esac

# What the prompt shows is chosen on the Terminal page of the settings window, which writes
# this file. It is looked at before each prompt, without starting a program, so terminals
# that are open follow. Without the file the prompt is as set here.
#   hide date time user host flag git     leave these out
#   between ·       stands between the parts; alone: a space
#   mark ➜          stands before the command; a root shell keeps the classic #
#   folders 2       so many of the last folders, 0 for all
#   lines 2         the mark has a line of its own
#   red             the mark is red after a command that failed
#   quiet           no fastfetch when a terminal opens
#   own \u \w \$     a PS1 of your own in place of all parts, where the terminal has colours. It can
#                   have ${__ps_git}, ${__ps_mark}, ${__ps_flag_now} and the colours ${__ui_...} in it
__ps_file=${XDG_CONFIG_HOME:-$HOME/.config}/bash-prompt.conf __ps_seen=none

__ps_choices() {
    local now= line key value part look between=/ hide=' ' folder='\w' off='\[\e[0m\]'
    [ -r "$__ps_file" ] && IFS= read -r -d '' now < "$__ps_file"
    [ "$now" = "$__ps_seen" ] && return
    __ps_seen=$now
    __ps_sym=❯ __ps_lines=1 __ps_red= __ps_quiet= __ps_hide_git= __ps_own= PROMPT_DIRTRIM=4
    while IFS= read -r line; do
        key=${line%% *} value=${line#"$key"}
        value=${value# }                        # spaces at the end stay: an own prompt ends with one
        case $key in
            hide)    hide=" $value " ;;
            between) between=${value:- } ;;
            mark)    __ps_sym=${value:-❯} ;;
            folders) [[ $value == [0-9] ]] && PROMPT_DIRTRIM=$value ;;
            lines)   [ "$value" = 2 ] && __ps_lines=2 ;;
            red)     __ps_red=1 ;;
            quiet)   __ps_quiet=1 ;;
            own)     [ -n "$__ps_color" ] && __ps_own=${value//'$?'/'${__ps_status}'} ;;
        esac
    done <<< "$now"
    [ "$EUID" -eq 0 ] && __ps_sym='#'
    [ "$PROMPT_DIRTRIM" = 1 ] && folder='\W'
    __ps_flag_now=$'\001\e[0m\002'${__ps_flag_look:+$'\001\e[0;48;2;227;10;23;1;38;2;255;255;255m\002'}$__ps_flag
    if [ -n "$__ps_own" ]; then
        __ps_form=$__ps_own __ps_lines=
        [[ $__ps_own == *'${__ps_git}'* ]] || __ps_hide_git=1
        return
    fi
    [[ $hide == *' git '* ]] && __ps_hide_git=1
    between=${between//[\\\$\`]/}              # the form is read like PS1
    __ps_form=
    for part in date time user host flag; do
        [[ $hide == *" $part "* ]] && continue
        [ -n "$__ps_form" ] && __ps_form+=${__ps_color:+"\[\e[0;38;2;${__ui_dim}m\]"}$between
        case $part in
            date) look="0;38;2;$__ui_soft"     value='\D{%d.%m.%Y}' ;;
            time) look="0;38;2;$__ui_soft"     value='\D{%H:%M}' ;;
            user) look="1;38;2;$__ui_accent"   value='\u' ;;
            host) look="0;38;2;$__ui_accent2"  value='\h' ;;
            flag) look=                        value=$__ps_flag ;;
        esac
        if [ -z "$__ps_color" ]; then
            __ps_form+=$value
        elif [ -n "$look" ]; then
            __ps_form+="\[\e[${look}m\]$value"
        else
            __ps_form+="$off$__ps_flag_look$value${__ps_flag_look:+$off}"
        fi
    done
    [ -n "$__ps_form" ] && __ps_form+=' '
    __ps_form+=${__ps_color:+"\[\e[1;38;2;${__ui_text}m\]"}$folder${__ps_color:+$off}
}

# Puts the prompt together before each command: what was chosen, the git branch (one
# `git status`, no index lock) and the input mark. Colour codes inside variables use the
# raw readline markers \001 and \002, because bash does not re-parse \[ \] after expansion.
__ps1_prompt() {
    __ps_status=$?
    local out line branch= oid= ab= dirty= ahead= behind= marks= tail= mark=$__ui_accent space=' '
    __ps_choices

    if [ -z "$__ps_hide_git" ] && out=$(GIT_OPTIONAL_LOCKS=0 git status --porcelain=v2 --branch -uno 2>/dev/null); then
        while IFS= read -r line; do
            case $line in
                '# branch.oid '*)  oid=${line#'# branch.oid '} ;;
                '# branch.head '*) branch=${line#'# branch.head '} ;;
                '# branch.ab '*)   ab=${line#'# branch.ab '} ;;
                '#'*) ;;
                *) dirty=1; break ;;
            esac
        done <<< "$out"
        [ "$branch" = '(detached)' ] && branch=${oid:0:7}
        if [ -n "$ab" ]; then
            ahead=${ab%% *}; ahead=${ahead#+}
            behind=${ab##* }; behind=${behind#-}
            [ "$ahead" != 0 ] && marks+=" ↑${ahead}"
            [ "$behind" != 0 ] && marks+=" ↓${behind}"
        fi
    fi

    [ "$__ps_lines" = 2 ] && space=$'\n'
    if [ -z "$__ps_color" ]; then
        [ -n "$branch" ] && tail=" (${branch}${dirty:+*}${marks})"
        line='$'
        [ "$EUID" -eq 0 ] && line='#'
        __ps_all="${__ps_form@P}$tail$space$line "
        return 0
    fi

    local on=$'\001' off=$'\002' esc=$'\e'
    local dark="${on}${esc}[0;38;2;${__ui_dim}m${off}" steel="${on}${esc}[0;38;2;${__ui_accent2}m${off}"
    local reset="${on}${esc}[0m${off}"
    if [ -n "$branch" ]; then
        tail+=" ${dark}(${steel}"$'\uE0A0'" ${branch}"
        [ -n "$dirty" ] && tail+="${on}${esc}[1;38;2;220;184;119m${off}*"
        [ -n "$marks" ] && tail+="${steel}${marks}"
        tail+="${dark})${reset}"
    fi
    [ -n "$__ps_red" ] && [ "$__ps_status" -ne 0 ] && mark='229;100;110'
    __ps_git=$tail __ps_mark="${on}${esc}[1;38;2;${mark}m${off}${__ps_sym}${reset}"
    if [ -n "$__ps_own" ]; then
        __ps_all=${__ps_form@P}
    else
        __ps_all="${__ps_form@P}$tail$space$__ps_mark "
    fi
}
__ps_choices

PS1='${debian_chroot:+($debian_chroot)}${__ps_all}'
# If this is an xterm set the title to user@host:dir
case "$TERM" in
xterm*|rxvt*)
    PS1="\[\e]0;${debian_chroot:+($debian_chroot)}\u@\h: \w\a\]$PS1"
    ;;
esac
case ";${PROMPT_COMMAND:-};" in
    *";__ps1_prompt;"*) ;;
    *) PROMPT_COMMAND="__ps1_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
esac
# <<< prompt <<<

# enable color support of ls and also add handy aliases
if [ -x /usr/bin/dircolors ]; then
    test -r ~/.dircolors && eval "$(dircolors -b ~/.dircolors)" || eval "$(dircolors -b)"
    alias ls='ls --color=auto'
    #alias dir='dir --color=auto'
    #alias vdir='vdir --color=auto'

    #alias grep='grep --color=auto'
    #alias fgrep='fgrep --color=auto'
    #alias egrep='egrep --color=auto'
fi

# colored GCC warnings and errors
#export GCC_COLORS='error=01;31:warning=01;35:note=01;36:caret=01;32:locus=01:quote=01'

# some more ls aliases
#alias ll='ls -l'
#alias la='ls -A'
#alias l='ls -CF'
if command -v eza >/dev/null 2>&1; then
    alias ls='eza --icons --group-directories-first'
fi
# Alias definitions.
# You may want to put all your additions into a separate file like
# ~/.bash_aliases, instead of adding them here directly.
# See /usr/share/doc/bash-doc/examples in the bash-doc package.

if [ -f ~/.bash_aliases ]; then
    . ~/.bash_aliases
fi

# enable programmable completion features (you don't need to enable
# this, if it's already enabled in /etc/bash.bashrc and /etc/profile
# sources /etc/bash.bashrc).
if ! shopt -oq posix; then
  if [ -f /usr/share/bash-completion/bash_completion ]; then
    . /usr/share/bash-completion/bash_completion
  elif [ -f /etc/bash_completion ]; then
    . /etc/bash_completion
  fi
fi



# With the colours of the Appearance page and with a logo of my own, when there are any.
# That logo is drawn with a font which only urxvt knows (~/.Xresources); other terminals
# show the red Devuan logo of config.jsonc.
fastfetch() {
    local options=() logo=~/.config/fastfetch/logo.txt
    if [ -r ~/.config/appearance/fastfetch.jsonc ]; then
        options+=(--config ~/.config/appearance/fastfetch.jsonc)
    fi
    if [[ $TERM == rxvt-unicode* && -r $logo ]]; then
        options+=(--logo-type file-raw --logo "$logo" --logo-width 40 --logo-height 15 --logo-padding-top 0)
    fi
    command fastfetch "${options[@]}" "$@"
}

if [ -t 1 ] && [ -z "$__ps_quiet" ] && command -v fastfetch >/dev/null 2>&1; then
    # The info panel is 64 columns and the logo 44
    # with its padding. Narrower terminals get the panel without a logo.
    __ff_cols=$(tput cols 2>/dev/null || echo 0)
    if [ "$__ff_cols" -ge 108 ]; then
        fastfetch
    else
        fastfetch --logo-type none
    fi
    unset __ff_cols
    printf '\n'
fi

# >>> Codex installer >>>
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) export PATH="$HOME/.local/bin:$PATH" ;;
esac
# <<< Codex installer <<<

export NVM_DIR="$HOME/.nvm"
if [ -s "$NVM_DIR/nvm.sh" ]; then
    # A child shell already inherits the selected Node version. Load nvm's
    # functions without re-running version selection and npm prefix checks.
    # Fresh logins and changed PATHs still use nvm's normal default selection.
    case "${NVM_BIN-}" in
        "$NVM_DIR"/versions/node/*/bin)
            if [ -x "$NVM_BIN/node" ] &&
               [ "$(command -v node)" = "$NVM_BIN/node" ]; then
                \. "$NVM_DIR/nvm.sh" --no-use
            else
                \. "$NVM_DIR/nvm.sh"
            fi
            ;;
        *) \. "$NVM_DIR/nvm.sh" ;;
    esac
fi
[ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"  # This loads nvm bash_completion
[ ! -r "$HOME/.cargo/env" ] || . "$HOME/.cargo/env"
