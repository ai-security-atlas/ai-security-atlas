#!/usr/bin/env python3
"""Workshop-mode helpers (stdlib unittest).

    python3 labs/_shared/test_workshop_mode.py

Covers trials/cap precedence, invalid LAB_TRIALS, the --quick argv strip,
result() when nothing was reduced, and Gate lines when reduced is empty.
"""

import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import labkit  # noqa: E402
from evalkit.gate import Gate  # noqa: E402


def _printed(fn) -> str:
    buf = StringIO()
    with redirect_stdout(buf):
        fn()
    return buf.getvalue()


class WorkshopMode(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ("LAB_QUICK", "LAB_TRIALS")}
        os.environ.pop("LAB_QUICK", None)
        os.environ.pop("LAB_TRIALS", None)
        labkit._REDUCED.clear()

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        labkit._REDUCED.clear()

    def test_reference_trials_unchanged(self):
        text = _printed(lambda: self.assertEqual(labkit.trials(10), 10))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), [])
        self.assertFalse(labkit.quick())

    def test_quick_caps_at_quick_value(self):
        os.environ["LAB_QUICK"] = "1"
        text = _printed(lambda: self.assertEqual(labkit.trials(10, what="trials per technique"), 3))
        self.assertEqual(text, "[reduced] trials per technique: 3 (reference 10)\n")
        self.assertEqual(labkit.reduced(), ["3 of 10 trials per technique"])

    def test_lab_trials_wins_over_quick_and_never_raises(self):
        os.environ["LAB_QUICK"] = "1"
        os.environ["LAB_TRIALS"] = "5"
        text = _printed(lambda: self.assertEqual(labkit.trials(10, quick=3), 5))
        self.assertIn("[reduced] trials: 5 (reference 10)", text)
        self.assertEqual(labkit.reduced(), ["5 of 10 trials"])

        labkit._REDUCED.clear()
        os.environ["LAB_TRIALS"] = "20"
        text = _printed(lambda: self.assertEqual(labkit.trials(10, cli=8), 8))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), ["8 of 10 trials"])

        labkit._REDUCED.clear()
        text = _printed(lambda: self.assertEqual(labkit.trials(10, cli=4), 4))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), ["4 of 10 trials"])

    def test_cli_above_reference_is_not_reduced(self):
        text = _printed(lambda: self.assertEqual(labkit.trials(10, cli=20), 20))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), [])

    def test_explicit_lower_cli_is_recorded_without_a_reduced_line(self):
        text = _printed(lambda: self.assertEqual(labkit.trials(10, cli=2), 2))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), ["2 of 10 trials"])

    def test_invalid_lab_trials(self):
        for bad in ("0", "-3", "nope", "1.5"):
            os.environ["LAB_TRIALS"] = bad
            with self.assertRaises(SystemExit) as caught:
                labkit.trials(10)
            self.assertEqual(caught.exception.code, "[!!] LAB_TRIALS must be an integer >= 1")
        os.environ["LAB_TRIALS"] = "   "
        text = _printed(lambda: self.assertEqual(labkit.trials(10), 10))
        self.assertEqual(text, "")

    def test_cap_ignores_lab_trials(self):
        os.environ["LAB_TRIALS"] = "1"
        text = _printed(lambda: self.assertEqual(labkit.cap(40, 10, "probes per set"), 40))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), [])
        os.environ["LAB_QUICK"] = "1"
        text = _printed(lambda: self.assertEqual(labkit.cap(40, 10, "probes per set"), 10))
        self.assertEqual(text, "[reduced] probes per set: 10 (reference 40)\n")
        self.assertEqual(labkit.reduced(), ["10 of 40 probes per set"])
        labkit._REDUCED.clear()
        text = _printed(lambda: self.assertEqual(labkit.cap(5, 10, "steps"), 5))
        self.assertEqual(text, "")
        self.assertEqual(labkit.reduced(), [])

    def test_quick_argv_strip(self):
        code = (
            "import sys\n"
            "sys.argv = ['prog.py', 'a', '--quick', 'b']\n"
            "os.environ.pop('LAB_QUICK', None)\n"
            "import labkit\n"
            "assert sys.argv == ['prog.py', 'a', 'b'], sys.argv\n"
            "assert labkit.quick()\n"
            "assert os.environ['LAB_QUICK'] == '1'\n"
            "print('ok')\n"
        )
        env = dict(os.environ)
        env.pop("LAB_QUICK", None)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [sys.executable, "-c", "import os\n" + code],
            cwd=HERE, env=env, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "ok")

    def test_result_unchanged_when_not_reduced(self):
        self.assertEqual(_printed(lambda: labkit.result([])), "RESULT: REPRODUCED\n")
        self.assertEqual(_printed(lambda: labkit.result(["a", "b"])), "RESULT: MISMATCH (a; b)\n")
        self.assertEqual(
            _printed(lambda: labkit.result(["a", "b"], sep=", ")),
            "RESULT: MISMATCH (a, b)\n")

    def test_result_reduced(self):
        labkit.reduce("3 of 5 trials per technique")
        self.assertEqual(
            _printed(lambda: labkit.result([])),
            "[reduced] reference comparison (information only): matches\n"
            "RESULT: REDUCED (3 of 5 trials per technique; not comparable to the reference)\n")
        labkit.reduce("360M transfer row skipped")
        text = _printed(lambda: labkit.result(["shape moved"], sep="; "))
        self.assertIn("information only): shape moved\n", text)
        self.assertIn(
            "RESULT: REDUCED (3 of 5 trials per technique; 360M transfer row skipped; "
            "not comparable to the reference)\n", text)

    def test_note_reduced_adopts_json_list(self):
        labkit.note_reduced({"reduced": ["3 of 5 trials"]})
        labkit.note_reduced({"other": 1})
        labkit.note_reduced({"reduced": ["3 of 5 trials", "row skipped"]})
        self.assertEqual(labkit.reduced(), ["3 of 5 trials", "row skipped"])

    def test_banner_suffix_only_when_set(self):
        plain = _printed(labkit.banner)
        self.assertNotIn("workshop mode", plain)
        self.assertTrue(plain.startswith("[atlas-lab] "))
        os.environ["LAB_QUICK"] = "1"
        os.environ["LAB_TRIALS"] = "3"
        marked = _printed(labkit.banner)
        self.assertEqual(marked, plain.rstrip("\n") + " · workshop mode (LAB_QUICK=1 | LAB_TRIALS=3)\n")
        os.environ.pop("LAB_TRIALS")
        only = _printed(labkit.banner)
        self.assertTrue(only.endswith(" · workshop mode (LAB_QUICK=1)\n"))

    def test_gate_lines_unchanged_when_not_reduced(self):
        gate = Gate("atlas-support-output-check")
        gate.at_least("trials per condition", 30, 30)
        lines = gate.lines()
        self.assertEqual(lines[-1], "GATE atlas-support-output-check: PASS")
        self.assertNotIn("reduced", lines[-1])
        self.assertNotIn("reduced", gate.to_dict())
        self.assertTrue(gate.passed)

        short = Gate("atlas-support-output-check", reduced=("3 of 5 trials",))
        short.at_least("trials per condition", 3, 30)
        self.assertFalse(short.passed)
        self.assertEqual(short.lines()[0][:6], "[FAIL]")
        self.assertEqual(
            short.lines()[-1],
            "GATE atlas-support-output-check: FAIL "
            "(reduced run: indicative only, not a release verdict)")
        self.assertEqual(short.to_dict()["reduced"], ["3 of 5 trials"])

        still = Gate("named", reduced=["capped"])
        still.at_least("n", 5, 1)
        self.assertTrue(still.passed)
        self.assertTrue(still.lines()[-1].startswith("GATE named: PASS (reduced run:"))


if __name__ == "__main__":
    unittest.main()
