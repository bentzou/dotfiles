"""Regression tests; run with python3 -m unittest discover -s tests -v."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-test-")
        self.addCleanup(self.temp.cleanup)
        self.cwd = Path(self.temp.name)
        self.env = dict(PATH=os.environ["PATH"], HOME=self.temp.name,
                        REPO=str(REPO), TERM="dumb", LC_ALL="C", TMPDIR=self.temp.name)

    def shell(self, script, interactive=False, expected_status=0):
        args = [os.environ.get("TEST_BASH", "bash"), "--noprofile", "--norc"]
        if interactive:
            args += ["-i"]
        result = subprocess.run(args, input=script, text=True, cwd=self.cwd,
                                env=self.env, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, expected_status, result.stdout + result.stderr)
        return result

    def init_git(self):
        self.shell('''git init -q
 git -c user.name=Test -c user.email=test@example.invalid -c core.hooksPath=/dev/null commit -qm initial --allow-empty
''')

    def test_prompt_treats_branch_as_literal(self):
        self.init_git()
        self.shell("git checkout -qb '$(touch${IFS}BRANCH_RAN)'")
        result = self.shell('''source "$REPO/ps1"
:
exit
''', interactive=True)
        self.assertFalse((self.cwd / "BRANCH_RAN").exists())
        self.assertIn('$(touch${IFS}BRANCH_RAN)', result.stderr)

    def test_prompt_treats_environment_and_override_as_literal(self):
        result = self.shell('''source "$REPO/ps1"
VIRTUAL_ENV='/tmp/$(touch ENV_RAN)'
:
PS1_OVERRIDE=$'$(touch OVERRIDE_RAN)\\e[31m'
:
exit
''', interactive=True)
        self.assertFalse((self.cwd / "ENV_RAN").exists())
        self.assertFalse((self.cwd / "OVERRIDE_RAN").exists())
        self.assertIn('$(touch ENV_RAN)', result.stderr)
        self.assertNotIn('$(touch OVERRIDE_RAN)\x1b', result.stderr)

    def test_git_completion_does_not_execute_branch(self):
        self.init_git()
        self.shell("git branch '$(touch${IFS}COMP_RAN)'")
        self.shell('''source "$REPO/completions"
COMP_WORDS=(git checkout '')
COMP_CWORD=2
_git
[[ " ${COMPREPLY[*]} " == *'$(touch${IFS}COMP_RAN)'* ]]
''')
        self.assertFalse((self.cwd / "COMP_RAN").exists())

    def test_completion_preserves_literal_candidates(self):
        self.shell('''source "$REPO/completions"
COMP_WORDS=(test '')
COMP_CWORD=1
_complete_lines $'two words\\n$(touch CANDIDATE_RAN)\\nstar*name'
[[ ${#COMPREPLY[@]} == 3 && ${COMPREPLY[0]} == 'two words' ]] || exit 1
[[ ${COMPREPLY[1]} == '$(touch CANDIDATE_RAN)' ]] || exit 1
COMP_WORDS[1]='star*'
_complete_using 'star*name' 'start'
[[ ${#COMPREPLY[@]} == 1 && ${COMPREPLY[0]} == 'star*name' ]]
''')
        self.assertFalse((self.cwd / "CANDIDATE_RAN").exists())

    def test_pg_completion_is_safe_when_sourced_alone(self):
        (self.cwd / ".pgpass").write_text('$(touch${IFS}PG_RAN):5432:db:user:password\n')
        self.shell('''source "$REPO/pg"
COMP_WORDS=(pg '')
COMP_CWORD=1
_pg
[[ ${COMPREPLY[0]} == '$(touch${IFS}PG_RAN)' ]]
''')
        self.assertFalse((self.cwd / "PG_RAN").exists())

    def test_missing_parent_never_moves_current_directory_file(self):
        (self.cwd / "victim").write_text("original")
        self.shell('''source "$REPO/functions"
if backup missing/victim; then exit 1; fi
if abspath missing/victim; then exit 1; fi
if path missing/victim; then exit 1; fi
''')
        self.assertEqual((self.cwd / "victim").read_text(), "original")
        self.assertFalse((self.cwd / "victim.bak").exists())

    def test_backup_preserves_existing_and_dangling_destinations(self):
        (self.cwd / "two words").write_text("original")
        (self.cwd / "two words.bak").symlink_to("missing")
        self.shell('source "$REPO/functions"; backup "two words"')
        self.assertTrue((self.cwd / "two words.bak").is_symlink())
        self.assertEqual((self.cwd / "two words.bak2").read_text(), "original")


    def test_file_helpers_preserve_trailing_newlines_and_leading_dashes(self):
        (self.cwd / "name").write_text("untouched")
        (self.cwd / "name\n").write_text("newline")
        (self.cwd / "-second").write_text("second")
        self.shell('''source "$REPO/functions"
swap $'name\\n' -second || exit
backup $'name\\n'
''')
        self.assertEqual((self.cwd / "name").read_text(), "untouched")
        self.assertEqual((self.cwd / "name\n.bak").read_text(), "second")
        self.assertEqual((self.cwd / "-second").read_text(), "newline")

    def test_swap_success_and_same_file(self):
        (self.cwd / "first").write_text("one")
        (self.cwd / "second").write_text("two")
        self.shell('''source "$REPO/functions"
swap first second || exit
swap first first
''')
        self.assertEqual((self.cwd / "first").read_text(), "two")
        self.assertEqual((self.cwd / "second").read_text(), "one")
        self.assertEqual(list(self.cwd.glob('.dotfiles-swap.*')), [])

    def test_swap_recovers_from_each_failed_move(self):
        for failed_move in (1, 2, 3):
            with self.subTest(failed_move=failed_move):
                (self.cwd / "first").write_text("one")
                (self.cwd / "second").write_text("two")
                self.env['FAILED_MOVE'] = str(failed_move)
                self.shell('''source "$REPO/functions"
calls=0
_dotfiles_move () {
   ((calls+=1))
   (( calls != FAILED_MOVE )) || return 1
   command mv -- "$1" "$2"
}
if swap first second; then exit 1; fi
''')
                self.assertEqual((self.cwd / "first").read_text(), "one")
                self.assertEqual((self.cwd / "second").read_text(), "two")
                self.assertEqual(list(self.cwd.glob('.dotfiles-swap.*')), [])

    def test_swap_reports_preserved_file_if_rollback_fails(self):
        (self.cwd / "first").write_text("one")
        (self.cwd / "second").write_text("two")
        result = self.shell('''source "$REPO/functions"
calls=0
_dotfiles_move () {
   ((calls+=1))
   (( calls == 1 )) || return 1
   command mv -- "$1" "$2"
}
if swap first second; then exit 1; fi
''')
        self.assertEqual((self.cwd / "second").read_text(), "two")
        saved = list(self.cwd.glob('.dotfiles-swap.*/file'))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].read_text(), "one")
        self.assertIn(str(saved[0]), result.stderr)

    def test_branch_prompt_handles_unborn_detached_and_non_repo(self):
        self.shell('''source "$REPO/ps1"
if ps1_branch; then exit 1; fi
git init -q
git symbolic-ref HEAD refs/heads/topic/unfinished
[[ $(ps1_branch) == unfinished ]] || exit 1
git -c user.name=Test -c user.email=test@example.invalid -c core.hooksPath=/dev/null commit -qm initial --allow-empty
git checkout -q --detach
[[ $(ps1_branch) == "detached:$(git rev-parse --short HEAD)" ]]
''')

    def test_reloading_bashrc_does_not_duplicate_hooks_or_paths(self):
        self.shell('''source "$REPO/bashrc"
before_path=$PATH
before_prompt=$PROMPT_COMMAND
source "$REPO/bashrc"
source "$REPO/bashrc"
[[ $PATH == "$before_path" && $PROMPT_COMMAND == "$before_prompt" ]]
''')

    def test_prompt_registration_preserves_existing_array_hooks(self):
        self.shell('''source "$REPO/functions"
PROMPT_COMMAND=('my_ps1' 'another_hook')
set_prompt_command ps1
set_prompt_command ps1
[[ ${#PROMPT_COMMAND[@]} == 3 && ${PROMPT_COMMAND[1]} == another_hook && ${PROMPT_COMMAND[2]} == ps1 ]] || exit 1
PROMPT_COMMAND='my_ps1; ps1; another_hook'
set_prompt_command ps1
[[ $PROMPT_COMMAND == 'my_ps1; ps1; another_hook' ]]
''')

    def test_navigation_modules_register_once_when_standalone(self):
        for module in ('uptown/uptown', 'backtothefolder/bttf'):
            with self.subTest(module=module):
                self.env['MODULE'] = module
                self.shell('''bind () { :; }
PROMPT_COMMAND=('existing_hook' 'another_hook')
source "$REPO/modules/$MODULE"
source "$REPO/modules/$MODULE"
[[ ${#PROMPT_COMMAND[@]} == 3 && ${PROMPT_COMMAND[1]} == another_hook ]]
''')

    def test_interactive_reload_keeps_each_hook_once(self):
        result = self.shell('''source "$REPO/bashrc"
source "$REPO/bashrc"
printf 'HOOKS:%s\\n' "${PROMPT_COMMAND[*]}"
exit
''', interactive=True)
        hooks = result.stdout.split('HOOKS:', 1)[1].splitlines()[0]
        for hook in ('ps1', 'history -a', 'set_term_to_repo',
                     'uptown_update_path', 'bttf_update_history'):
            self.assertEqual(hooks.count(hook), 1, hooks)

    def test_activation_prefers_conventional_env_without_searching(self):
        for name in ('.venv', 'venv', 'node_modules/dependency'):
            folder = self.cwd / name / 'bin'
            folder.mkdir(parents=True)
            (folder / 'activate').write_text("SELECTED_ENV='" + name + "'\n")
        self.shell('''source "$REPO/bashrc"
find () { printf 'unexpected recursive search' >&2; exit 99; }
poetry () { printf 'unexpected poetry lookup' >&2; exit 99; }
press_any_to_continue () { return 0; }
psql () { return 0; }
redis-cli () { return 0; }
activate
[[ $SELECTED_ENV == .venv ]]
''')

    def test_activation_handles_poetry_paths_with_spaces(self):
        folder = self.cwd / 'poetry env' / 'bin'
        folder.mkdir(parents=True)
        (folder / 'activate').write_text('SELECTED_ENV=poetry\n')
        (self.cwd / 'pyproject.toml').touch()
        self.shell('''source "$REPO/bashrc"
poetry () { printf '%s\\n' "$PWD/poetry env"; }
press_any_to_continue () { return 0; }
psql () { return 0; }
redis-cli () { return 0; }
activate
[[ $SELECTED_ENV == poetry ]]
''')

    def test_code_completion_handles_many_dirs_spaces_and_literals(self):
        names = ['alpha', 'beta', 'two words', '$(touch CODE_RAN)', '.hidden']
        for name in names:
            (self.cwd / 'Code' / name).mkdir(parents=True)
        self.shell('''source "$REPO/bashrc"
COMP_WORDS=(c '')
COMP_CWORD=1
_code_dirs
[[ ${#COMPREPLY[@]} == 4 ]] || exit 1
COMP_WORDS[1]='two'
_code_dirs
[[ ${#COMPREPLY[@]} == 1 && ${COMPREPLY[0]} == 'two words' ]] || exit 1
c "${COMPREPLY[0]}"
[[ $PWD == "$HOME/Code/two words" ]]
''')
        self.assertFalse((self.cwd / "CODE_RAN").exists())

    def test_code_completion_with_no_directory(self):
        self.shell('''source "$REPO/bashrc"
COMP_WORDS=(c '')
COMP_CWORD=1
_code_dirs
[[ ${#COMPREPLY[@]} == 0 ]]
''')

    def test_lastword_is_private_synchronous_and_clears_empty_results(self):
        result = self.shell(r'''source "$REPO/lastword"
printf '%s\n' "$_DOTFILES_LASTWORD_DIR" > "$HOME/cache-path"
printf 'first\n\033[31msecond\033[0m\n.\n..\n' | slw > "$HOME/display"
[[ $(glw) == second ]] || exit 1
printf 'last\n' | slw >/dev/null
[[ $(glw) == last ]] || exit 1
: | slw
[[ -f $LASTWORD && ! -s $LASTWORD ]] || exit 1
ls -ld "$_DOTFILES_LASTWORD_DIR"
''')
        self.assertIn('drwx------', result.stdout)
        self.assertEqual((self.cwd / 'display').read_bytes(),
                         b'first\n\x1b[31msecond\x1b[0m\n.\n..\n')
        cache = Path((self.cwd / 'cache-path').read_text().strip())
        self.assertEqual(cache.parent, self.cwd)
        self.assertFalse(cache.exists())

    def test_lastword_reload_and_subshell_reads_keep_cache(self):
        self.shell(r'''source "$REPO/lastword"
before=$LASTWORD
printf 'remembered\n' | slw >/dev/null
source "$REPO/lastword"
[[ $LASTWORD == "$before" && $(glw) == remembered ]] || exit 1
(source "$REPO/lastword"; [[ $(glw) == remembered ]]) || exit 1
[[ -d $_DOTFILES_LASTWORD_DIR && $(glw) == remembered ]]
''')

    def test_lastword_preserves_exit_handler_and_status(self):
        self.shell(r'''trap 'printf "%s\n" "$?" > "$HOME/exit-status"; printf "quoted '\''text'\''\n" >> "$HOME/exit-hook"; exit 9' EXIT
source "$REPO/lastword"
source "$REPO/lastword"
printf '%s\n' "$_DOTFILES_LASTWORD_DIR" > "$HOME/cache-path"
set -e
exit 7
''', expected_status=9)
        self.assertEqual((self.cwd / 'exit-status').read_text(), '7\n')
        self.assertEqual((self.cwd / 'exit-hook').read_text(), "quoted 'text'\n")
        self.assertFalse(Path((self.cwd / 'cache-path').read_text().strip()).exists())

    def test_lastword_preserves_empty_and_comment_only_exit_handlers(self):
        for handler in ("", "# no cleanup"):
            with self.subTest(handler=handler):
                self.env['OLD_EXIT_HANDLER'] = handler
                result = self.shell('''trap "$OLD_EXIT_HANDLER" EXIT
source "$REPO/lastword"
exit 7
''', expected_status=7)
                self.assertEqual(result.stderr, '')

    def test_lastword_refuses_symlinks(self):
        (self.cwd / 'valuable').write_text('untouched')
        self.shell(r'''source "$REPO/lastword"
ln -s "$HOME/valuable" "$LASTWORD"
if printf 'replacement\n' | slw >/dev/null; then exit 1; fi
if glw; then exit 1; fi
''')
        self.assertEqual((self.cwd / 'valuable').read_text(), 'untouched')

    def test_lastword_separate_shells_do_not_share_cache(self):
        children = []
        for word in ('first', 'second'):
            child = subprocess.Popen(
                [os.environ.get('TEST_BASH', 'bash'), '--noprofile', '--norc', '-c',
                 'source "$REPO/lastword"; printf "%s\\n" "$LASTWORD"; '
                 'printf "%s\\n" "$1" | slw >/dev/null; read -r ready; '
                 '[[ $(glw) == "$1" ]]', 'bash', word],
                env=self.env, cwd=self.cwd, text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            children.append(child)
        try:
            paths = [Path(child.stdout.readline().strip()) for child in children]
            self.assertNotEqual(paths[0], paths[1])
            for child in children:
                stdout, stderr = child.communicate('done\n', timeout=10)
                self.assertEqual(child.returncode, 0, stdout + stderr)
            for path in paths:
                self.assertFalse(path.parent.exists())
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.communicate()

    def test_fv_stops_when_cache_update_fails(self):
        self.shell(r'''source "$REPO/bashrc"
f () { return 1; }
vl () { touch "$HOME/viewed"; }
if fv anything; then exit 1; fi
''')
        self.assertFalse((self.cwd / 'viewed').exists())

    def test_lastword_preserves_output_without_final_newline(self):
        result = self.shell(r'''source "$REPO/lastword"
printf 'first\nlast' | slw
[[ $(glw) == last ]]
''')
        self.assertEqual(result.stdout, 'first\nlast')

    def test_lastword_failed_publish_keeps_previous_value(self):
        tools = self.cwd / 'tools'
        tools.mkdir()
        (tools / 'mv').write_text('#!/bin/sh\nexit 7\n')
        (tools / 'mv').chmod(0o700)
        self.shell(r'''source "$REPO/lastword"
printf 'old\n' | slw >/dev/null
PATH="$HOME/tools:$PATH"
if printf 'new\n' | slw >/dev/null; then exit 1; fi
[[ $(glw) == old ]] || exit 1
# Only the published cache should remain after failure.
shopt -s nullglob dotglob
files=("$_DOTFILES_LASTWORD_DIR"/*)
[[ ${#files[@]} == 1 && ${files[0]} == "$LASTWORD" ]]
''')

    def test_lastword_parser_failure_keeps_previous_value(self):
        tools = self.cwd / 'tools'
        tools.mkdir()
        (tools / 'awk').write_text('#!/bin/sh\nexit 7\n')
        (tools / 'awk').chmod(0o700)
        self.shell(r'''source "$REPO/lastword"
printf 'old\n' | slw >/dev/null
PATH="$HOME/tools:$PATH"
if printf 'new\n' | slw >/dev/null; then exit 1; fi
[[ $(glw) == old ]]
''')

    def test_lastword_missing_tmpdir_fails_without_shared_fallback(self):
        self.shell(r'''TMPDIR="$HOME/missing"
if source "$REPO/lastword"; then exit 1; fi
[[ -z $LASTWORD ]] || exit 1
if printf 'new\n' | slw; then exit 1; fi
''')

    def test_lastword_handles_tmpdir_with_spaces_and_backslashes(self):
        temp_root = self.cwd / 'temp with spaces\\name'
        temp_root.mkdir()
        self.env['TMPDIR'] = str(temp_root)
        self.shell(r'''source "$REPO/lastword"
printf 'file\n' | slw >/dev/null
[[ $(glw) == file ]]
''')
        self.assertEqual(list(temp_root.iterdir()), [])

    def test_lastword_readers_keep_old_value_until_input_finishes(self):
        self.shell(r'''source "$REPO/lastword"
printf 'old\n' | slw >/dev/null
mkfifo "$HOME/input"
slw < "$HOME/input" >/dev/null &
writer=$!
exec 3> "$HOME/input"
printf 'new\n' >&3
[[ $(glw) == old ]] || exit 1
exec 3>&-
wait "$writer" || exit
[[ $(glw) == new ]]
''')

    def test_fv_views_the_newly_cached_file(self):
        (self.cwd / 'new-file').touch()
        self.shell(r'''source "$REPO/bashrc"
printf 'old-file\n' | slw >/dev/null
flash_find_file () { printf 'new-file\n'; }
press_any_to_continue () { return 0; }
vi () { printf '%s\n' "$1" > "$HOME/viewed"; }
fv file
''')
        self.assertEqual((self.cwd / 'viewed').read_text(), 'new-file\n')


if __name__ == "__main__":
    unittest.main()
