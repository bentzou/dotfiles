#!/bin/bash
# Isolated regression checks; no network, sudo, or live home-directory writes.
set -e
repo=$(builtin cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
command mkdir -p "$scratch/repo with spaces" "$scratch/home"
command cp "$repo/setuphome" "$repo/functions" "$scratch/repo with spaces/"
export HOME="$scratch/home"
# Simulate aliases already loaded in the user's interactive shell.
shopt -s expand_aliases
alias mkdir='mkdir -pv'
alias cp='cp -i'
alias mv='mv -i'
source "$scratch/repo with spaces/setuphome"
fail () { echo "FAIL: $*" >&2; exit 1; }
test_platform=Linux
uname () { echo "$test_platform"; }
getent () { echo 'tester:x:1000:1000::/tmp:/bin/bash'; }
dscl () { echo 'UserShell: /bin/zsh'; }
chsh () { printf '%s\n' "$*" >> "$scratch/chsh"; }
defaults () { printf '%s\n' "$*" >> "$scratch/defaults"; }

# Fresh Ubuntu and repeat setup; exact matching handles spaces in the repo path.
init_bash
init_macos_defaults
[[ ! -e "$scratch/chsh" && ! -e "$scratch/defaults" ]] || fail 'Linux platform handling'
! grep -q BASH_SILENCE "$HOME/.bash_profile" || fail 'macOS variable on Linux'
command cp "$HOME/.bash_profile" "$scratch/profile"
command cp "$HOME/.bashrc" "$scratch/rc"
init_bash
cmp "$scratch/profile" "$HOME/.bash_profile"
cmp "$scratch/rc" "$HOME/.bashrc"
# Ubuntu's .profile sources .bashrc; the generated login hook must not do it twice.
printf 'source "$HOME/.bashrc"\n' > "$HOME/.profile"
printf 'echo loaded >> "%s/loads"\n' "$scratch" > "$SOURCE_DIR/bashrc"
bash --noprofile --norc -ic 'source "$HOME/.bash_profile"' 2> "$scratch/shell-stderr"
[[ $(wc -l < "$scratch/loads") -eq 1 ]] || fail 'login loaded bashrc more than once'

# macOS invokes its native account lookup and defaults command.
test_platform=Darwin
init_bash
init_macos_defaults
grep -q -- '-s /bin/bash' "$scratch/chsh"
grep -q BASH_SILENCE "$HOME/.bash_profile"
grep -q com.google.Chrome "$scratch/defaults"
defaults () { return 23; }
if init_macos_defaults; then fail 'defaults failure swallowed'; fi
test_platform=Linux

# Existing files, directories, and dangling backup links are all preserved.
printf original > "$HOME/config"
command ln -s missing "$HOME/config.bak"
link_config "$SOURCE_DIR/inputrc" "$HOME/config" > "$scratch/backup-output"
[[ $(cat "$HOME/config.bak2") == original ]] || fail 'backup lost'
[[ -L "$HOME/config.bak" ]] || fail 'dangling backup overwritten'
[[ -z $(link_config "$SOURCE_DIR/inputrc" "$HOME/config") ]] || fail 'repeat link is noisy'
command mkdir "$HOME/directory"
link_config "$SOURCE_DIR/inputrc" "$HOME/directory" > /dev/null
[[ -d "$HOME/directory.bak" && -L "$HOME/directory" ]] || fail 'directory backup'

# Do not overwrite unrelated Git includes or add duplicate includes.
git config --global --add include.path /other/config
init_git
init_git
[[ $(git config --global --get-all include.path | wc -l) -eq 2 ]] || fail 'Git include handling'

# Preserve private application settings and keep starter updates separate.
printf starter > "$scratch/starter"
printf private > "$HOME/live"
link_private_config "$scratch/starter" "$SOURCE_DIR/local/config" "$HOME/live" > /dev/null
[[ $(cat "$SOURCE_DIR/local/config") == private ]] || fail 'private settings overwritten'
printf changed > "$scratch/starter"
link_private_config "$scratch/starter" "$SOURCE_DIR/local/config" "$HOME/live"
[[ $(cat "$HOME/live") == private ]] || fail 'starter replaced private settings'

# A failed download must not leave a partial file treated as installed.
curl () { printf partial > "$3"; return 22; }
if init_vim; then fail 'download failure swallowed'; fi
[[ ! -e "$HOME/.vim/autoload/pathogen.vim" ]] || fail 'partial pathogen installed'

# Run the orchestrator with external and privileged work stubbed out.
git () { printf '%s\n' "$*" >> "$scratch/git-calls"; }
init_vim () { :; }
init_claude () { :; }
init_codex () { :; }
init_git () { :; }
init_ghostty () { :; }
init_ccstatusline () { :; }
theresnoplacelikehome > "$scratch/output"
grep -Fq -- "-C $SOURCE_DIR submodule update --init --quiet" "$scratch/git-calls"
grep -q 'Dotfiles configured.' "$scratch/output"
init_vim () { return 42; }
if theresnoplacelikehome > "$scratch/output" 2> "$scratch/error"; then
   fail 'setup failure swallowed'
fi
grep -q 'Setup failed: init_vim' "$scratch/error"
! grep -q 'Dotfiles configured.' "$scratch/output" || fail 'false success message'
echo 'setuphome tests passed'
