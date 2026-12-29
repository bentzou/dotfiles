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
                        REPO=str(REPO), TERM="dumb", LC_ALL="C")

    def shell(self, script, interactive=False):
        args = [os.environ.get("TEST_BASH", "bash"), "--noprofile", "--norc"]
        if interactive:
            args += ["-i"]
        result = subprocess.run(args, input=script, text=True, cwd=self.cwd,
                                env=self.env, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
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


if __name__ == "__main__":
    unittest.main()
