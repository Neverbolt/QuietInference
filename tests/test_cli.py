"""Exercise the installed module entry point without hardware or a display."""

import subprocess
import sys
import unittest

from quietinference import __version__


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "quietinference", *args],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_version(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), __version__)

    def test_help(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--demo", result.stdout)
        self.assertIn("--agent-path", result.stdout)

    def test_invalid_argument(self):
        result = self.run_cli("--unknown")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
