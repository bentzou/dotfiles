#!/bin/bash

# PS1
red_b='\033[1;31m'
green_b='\033[1;32m'
yellow_b='\033[1;33m'
lightblue='\033[94m'
lightgreen='\033[92m'
default='\033[0m'

ps1_branch () {
   local br
   local max_len=30

   br=$(git symbolic-ref --quiet --short HEAD 2>/dev/null) || {
      br=$(git rev-parse --short HEAD 2>/dev/null) || return
      br="detached:$br"
   }
   br=${br##*/}
   (( ${#br} > max_len )) && br="${br:0:max_len-2}.."
   printf '%s' "${br//[[:cntrl:]]/}"
}

ps1_prefix () {
   # Keep repository/environment text out of the PS1 source. Bash expands these
   # literal parameter references once, without executing their contents.
   DOTFILES_PROMPT_OVERRIDE=${PS1_OVERRIDE:-}
   DOTFILES_PROMPT_OVERRIDE=${DOTFILES_PROMPT_OVERRIDE//[[:cntrl:]]/}
   if [[ -n $DOTFILES_PROMPT_OVERRIDE ]]; then
      PS1='\['"$yellow_b"'\]${DOTFILES_PROMPT_OVERRIDE}\['"$default"'\]'
      return
   fi

   local color="$green_b"
   DOTFILES_PROMPT_ENV=${VIRTUAL_ENV:-}
   DOTFILES_PROMPT_ENV=${DOTFILES_PROMPT_ENV##*/}
   DOTFILES_PROMPT_ENV=${DOTFILES_PROMPT_ENV//[[:cntrl:]]/}
   DOTFILES_PROMPT_BRANCH=$(ps1_branch)
   PS1=''
   if [[ -n $DOTFILES_PROMPT_ENV ]]; then
      PS1='\['"$green_b"'\]${DOTFILES_PROMPT_ENV}\['"$default"'\]'
   fi
   if [[ -n $DOTFILES_PROMPT_BRANCH ]]; then
      [[ -z $PS1 ]] || PS1+=','
      case "$DOTFILES_PROMPT_BRANCH" in main|master) color="$red_b";; esac
      PS1+='\['"$color"'\]${DOTFILES_PROMPT_BRANCH}\['"$default"'\]'
   fi
   [[ -n $PS1 ]] || PS1='\['"$lightblue"'\]ben\['"$default"'\]'
}

ps1 () {
   ps1_prefix
   PS1+='\['"$lightblue"'\] \w> \[\e[m\]'
}

# Also support sourcing this file on its own.
if ! declare -F set_prompt_command >/dev/null; then
   source "$(dirname "${BASH_SOURCE[0]}")/functions"
fi
set_prompt_command ps1
